#!/usr/bin/env python3
"""媒体与全站文档自查：WaveAPI v3 目录真相 ↔ 页面。只读，不改文件。

用法：
  python3 _meta/tools/media-check/check.py [--catalog https://wave.qingbo.ai/api/qingbo/portal/catalog | /path/to/catalog.json] [--files a.mdx b.mdx ...]

检查项：
  1. docs.json 里每个 page 都有 .mdx；cn/en 导航结构镜像；未入导航的非归档页告警
  2. 页面里出现的模型 ID：停用模型不得出现在在售 api-reference 页（changelog 与下架归档页例外）
  3. ParamField 的字段名必须在该页所涉模型声明的参数集合里（对齐 Go service/unified_task.go ValidateUnifiedTaskParams）
  4. 同一行两个未转义 $（SOP §8）
  5. SOP §7.4 黑话与逆向/官转禁用词 grep
  6. cn/en 结构对照：二级标题序列、ParamField 数量、CodeGroup 数量
  7. 覆盖率：全部已上架媒体模型必须至少在一个在售 cn/api-reference 页出现
  8. WaveAPI v3 任务响应与供应商脱敏校验：禁止旧版 completed_at / 字符串百分比 progress / 数组 url / 暴露 apimart 等上游私有标识 / 行内代码反斜杠 \$
"""
import argparse, glob, json, os, re, sys, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument(
    "--catalog",
    default="https://wave.qingbo.ai/api/qingbo/portal/catalog",
    help="WaveAPI v3 portal catalog URL, local catalog JSON file, or legacy go/catalog directory",
)
ap.add_argument("--files", nargs="*")
args = ap.parse_args()

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
os.chdir(ROOT)

PLATFORM = {"model", "action", "params", "callback_url", "callback_events", "ref_task_id", "n", "seed", "prompt"}
ALIASES = {
    "image_urls": "image_url",
    "image_url": "image_urls",
    "video_urls": "video_url",
    "video_url": "video_urls",
    "audio_urls": "audio_url",
    "audio_url": "audio_urls",
}
KNOWN_RETIRED = {
    "gpt-image-1", "gpt-image-1.5", "seedance-1.5-pro", "imagen-4", "imagen-4.0",
    "sora-2", "sora-2-pro", "veo3", "veo2", "gpt-4o-image",
    "claude-opus-4-5", "claude-sonnet-4-5", "deepseek-v3.1-terminus", "deepseek-v3.2-exp",
    "gemini-2.5-flash-lite", "gemini-2.5-pro", "glm-4.6", "glm-4.7", "gpt-4.1-nano",
    "grok-build-0.1", "kimi-k2.7-code-highspeed", "mimo-v2.5-pro", "minimax-m2.1",
    "minimax-m2.7", "o1", "o3-mini", "o4-mini",
}

def build_params(cap, modality):
    cap = cap or {}
    params = (
        set(cap.get("supported_common_params") or [])
        | set(cap.get("required_common_params") or [])
        | {p["name"] for p in (cap.get("specific_parameters") or []) if isinstance(p, dict) and p.get("name")}
        | PLATFORM
    )
    for k in list(params):
        if k in ALIASES:
            params.add(ALIASES[k])
    if cap.get("qualities") or cap.get("default_quality"):
        params.add("quality")
    if cap.get("aspect_ratios") or cap.get("default_aspect_ratio"):
        params.add("aspect_ratio")
    if cap.get("resolutions") or cap.get("default_resolution"):
        params.add("resolution")
    if cap.get("durations") or cap.get("duration_range") or cap.get("duration_special"):
        params.add("duration")
    if cap.get("default_generate_audio") is not None:
        params.add("generate_audio")
    if cap.get("speech"):
        params |= {"input", "voice", "response_format", "speed"}
    if modality == "audio" and "tts" not in (cap.get("supported_actions") or []) and not cap.get("supported_actions"):
        params |= {"file"}
    return params

groups = {}
if args.catalog.startswith(("http://", "https://")):
    req = urllib.request.Request(args.catalog, headers={"User-Agent": "WaveAPI-Doc-Check/3.0"})
    raw = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
    items = raw["data"]["items"]
elif os.path.isfile(args.catalog):
    raw = json.load(open(args.catalog, encoding="utf-8"))
    items = raw["data"]["items"] if isinstance(raw.get("data"), dict) else raw.get("items", [])
else:
    items = None
    for f in glob.glob(os.path.join(args.catalog, "families", "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        live = {r["group_name"] for r in d.get("routes", []) if r.get("status") == 1}
        for g in d["groups"]:
            groups[g["group_name"]] = {
                "on": bool(g.get("enable")) and g["group_name"] in live,
                "params": build_params(g.get("capabilities"), g.get("modality")),
                "modality": g.get("modality"),
                "family": d["family"],
            }

if items is not None:
    for g in items:
        gid = g.get("id") or g.get("code")
        cap = g.get("capabilities") or {}
        modality = g.get("modality") or cap.get("modality")
        groups[gid] = {
            "on": g.get("availability", "available") == "available",
            "params": build_params(cap, modality),
            "modality": modality,
            "family": g.get("vendor") or "unknown",
        }

for rid in KNOWN_RETIRED:
    if rid not in groups:
        groups[rid] = {"on": False, "params": set(), "modality": "retired", "family": "retired"}

on = {k for k, v in groups.items() if v["on"]}
problems = []
def P(kind, where, msg):
    problems.append((kind, where, msg))

# ── 1. docs.json ──
docs = json.load(open("docs.json", encoding="utf-8"))
def walk(pages, out):
    for p in pages:
        if isinstance(p, str):
            out.append(p)
        else:
            if p.get("root"):
                out.append(p["root"])
            walk(p.get("pages", []), out)

nav = {}
for lang in docs["navigation"]["languages"]:
    out = []
    for tab in lang["tabs"]:
        for grp in tab.get("groups", []):
            walk(grp["pages"], out)
    nav[lang["language"]] = out

for lang, pages in nav.items():
    for p in pages:
        if not os.path.exists(p + ".mdx"):
            P("nav", "docs.json", f"{p} 没有对应 .mdx")

cn_set = {p[3:] for p in nav.get("cn", [])}
en_set = {p[3:] for p in nav.get("en", [])}
for p in sorted(cn_set - en_set):
    P("nav", "docs.json", f"cn 有 en 没有：{p}")
for p in sorted(en_set - cn_set):
    P("nav", "docs.json", f"en 有 cn 没有：{p}")

retired_banner_re = re.compile(r"<Warning>[\s\S]{0,400}?(?:下架|退役|归档|存档|retired|delisted|archive|shut down)", re.I)
for f in sorted(glob.glob("cn/api-reference/**/*.mdx", recursive=True) + glob.glob("en/api-reference/**/*.mdx", recursive=True)):
    if f[:-4] not in nav.get(f[:2], []):
        head = open(f, encoding="utf-8").read(800)
        if not retired_banner_re.search(head):
            P("nav", f, "不在 docs.json 导航里且未标注下架归档 <Warning>")

# ── 2–6. 页面扫描 ──
files = args.files or sorted(glob.glob("cn/api-reference/**/*.mdx", recursive=True) + glob.glob("en/api-reference/**/*.mdx", recursive=True))
id_re = re.compile(r"`([a-z0-9][a-z0-9.\-]*)`")
pf_re = re.compile(r'<ParamField\s+(?:body|query|path)="([^"]+)"')
banned_cn = re.compile(r"验收|渠道|预扣|实测|联调|本轮|本批|模型组|不承诺|照抄|本页未列出|见上一节|写在表下|怎么选|拿全|就够|花多少|型号|我们|本站|逆向|官转")
banned_en = re.compile(r"acceptance|not accepted|route-declared|quota is reserved|exercised|do not budget|when unsure|before you send it|not listed on this page|Official vs reverse|\(Reverse\)|reverse (?:route|line|tier)s?", re.I)

struct = {}
for f in files:
    text = open(f, encoding="utf-8").read()
    lang = f[:2]
    in_nav = f[:-4] in nav.get(lang, [])
    ids = {m for m in id_re.findall(text) if m in groups}
    if "api-reference" in f and in_nav and not any(seg in f for seg in ("/tools/", "/account/", "/task/", "/assets/")):
        for m in sorted(ids):
            if not groups[m]["on"]:
                P("id", f, f"停用模型 `{m}` 仍出现在在售页面")
        if "/text/" not in f:
            allowed = set().union(*(groups[m]["params"] for m in ids if groups[m]["on"])) if ids else set()
            for name in pf_re.findall(text):
                base = name.split("[")[0].split(".")[0]
                if ids and base not in allowed:
                    P("param", f, f"ParamField `{name}` 不在所涉模型声明的参数里")

    inb = False
    h2 = []
    npf = 0
    ncg = 0
    is_media_or_task = any(seg in f for seg in ("/image/", "/video/", "/audio/", "/task/"))
    for i, line in enumerate(text.splitlines(), 1):
        if re.match(r"^\s*```", line):
            inb = not inb
            continue
        if inb:
            if in_nav and is_media_or_task:
                if '"completed_at"' in line:
                    P("v3_contract", f"{f}:{i}", "旧版 v2 任务字段 completed_at（v3 应为 finished_at）")
                if re.search(r'"progress"\s*:\s*"\d+%"', line):
                    P("v3_contract", f"{f}:{i}", "旧版 v2 字符串百分比 progress（v3 应为 0–100 整数）")
                if re.search(r'"url"\s*:\s*\[', line):
                    P("v3_contract", f"{f}:{i}", "旧版 v2 数组格式 result.*.url（v3 应为字符串）")
                if "apimart" in line.lower():
                    P("v3_contract", f"{f}:{i}", "暴露上游聚合供应商私有标识 apimart")
            continue
        if len(re.findall(r"(?<!\\)\$", line)) >= 2:
            P("dollar", f"{f}:{i}", line.strip()[:80])
        if any("\\$" in span for span in re.findall(r"`([^`]+)`", line)):
            P("dollar", f"{f}:{i}", f"行内反引号内禁止写 \\$：{line.strip()[:60]}")
        if "api-reference" in f and "changelog" not in f and in_nav:
            m = (banned_cn if lang == "cn" else banned_en).search(line)
            if m:
                P("wording", f"{f}:{i}", f"「{m.group(0)}」 {line.strip()[:70]}")
            if is_media_or_task and ("url[]" in line or "url 是数组" in line or "url is an array" in line.lower()):
                P("v3_contract", f"{f}:{i}", f"旧版 v2 数组 url 描述：{line.strip()[:60]}")
        if line.startswith("## "):
            h2.append(line[3:].strip())
        if "<ParamField" in line:
            npf += 1
        if "<CodeGroup>" in line:
            ncg += 1
    struct[f] = (h2, npf, ncg)

for f in files:
    if f.startswith("cn/"):
        twin = "en/" + f[3:]
        if twin not in struct:
            if os.path.exists(twin):
                continue
            P("parity", f, "没有 en 同位置页")
            continue
        a, b = struct[f], struct[twin]
        if len(a[0]) != len(b[0]):
            P("parity", f, f"二级标题数 cn={len(a[0])} en={len(b[0])}")
        if a[1] != b[1]:
            P("parity", f, f"ParamField 数 cn={a[1]} en={b[1]}")
        if a[2] != b[2]:
            P("parity", f, f"CodeGroup 数 cn={a[2]} en={b[2]}")

# ── 7. 覆盖：启用媒体模型是否至少在一个在售 cn/api-reference 页出现 ──
if not args.files:
    seen = set()
    for p in nav.get("cn", []):
        if p.startswith("cn/api-reference/") and os.path.exists(p + ".mdx"):
            seen |= {m for m in id_re.findall(open(p + ".mdx", encoding="utf-8").read()) if m in groups}
    for g in sorted(on):
        if groups[g]["modality"] not in ("text", "embedding") and g not in seen:
            P("coverage", "cn/api-reference", f"已上架媒体模型 `{g}`（{groups[g]['family']}）未在任何在售页面提到")

for kind in ("nav", "coverage", "id", "param", "v3_contract", "parity", "dollar", "wording"):
    rows = [p for p in problems if p[0] == kind]
    if rows:
        print(f"\n## {kind} ({len(rows)})")
        for _, where, msg in rows:
            print(f"  {where}: {msg}")

print(f"\n{len(problems)} problems" if problems else "\nOK: 0 problems")
sys.exit(1 if problems else 0)
