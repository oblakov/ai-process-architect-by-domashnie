import html as _html
import json

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="AI Process Architect", layout="wide")

BASE = "http://localhost:8080/api/processes"

# название, ключ в ответе /calculate, единица, тип форматирования
KPI_ROWS = [
    ("Активное время", "activeMinutes", "мин", "min"),
    ("Время ожидания", "waitingMinutes", "мин", "min"),
    ("Полный цикл", "fullTime", "мин", "min"),
    ("Трудозатраты", "hourMonth", "ч/мес", "hours"),
    ("Стоимость", "moneyMonth", "₽/мес", "rub"),
]

# допустимые технологии To-Be (to_be.schema.json)
TECHS = ["manual", "none", "rules_api", "rpa", "classic_ml",
         "ocr_llm_human_review", "llm_assistant", "template_automation"]
NON_AUTO = ["manual", "none"]                       # единственные варианты для manual_only
TECH_LABELS = {
    "manual": "Ручная операция",
    "none": "Без изменений",
    "rules_api": "Правила / API",
    "rpa": "RPA",
    "classic_ml": "Классический ML",
    "ocr_llm_human_review": "OCR + LLM + проверка человеком",
    "llm_assistant": "LLM-ассистент (без автономного решения)",
    "template_automation": "Шаблонная автоматизация",
}
MODES = ["Без изменений", "Значение, мин", "Коэффициент"]   # для времени: либо значение, либо коэффициент
POLICY_NOTE = {
    "manual_only": "Ручной этап: автоматизация запрещена",
    "human_review": "Решение за человеком (human review)",
}
SCN_PREFIXES = ("tech_", "pmode_", "pval_", "pfac_", "passm_", "wmode_", "wval_", "wfac_", "wassm_", "hc_", "rat_")


# ───────── Чистые функции (без Streamlit) ─────────
def fmt(x, kind="min"):
    """Минуты и часы — до 1 знака, рубли — целые (до 1000: 2 знака); хвостовые нули убираются."""
    if x is None:
        return "—"
    if kind == "rub":
        s = f"{x:,.2f}" if abs(x) < 1000 else f"{x:,.0f}"
    else:
        s = f"{x:,.1f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(",", "\u00a0").replace(".", ",")


def pct(a, b):
    """Сокращение в %, как в методике; при a = 0 показатель не определён."""
    return round((a - b) / a * 100) if a and b is not None else None


def tech_label(code):
    return TECH_LABELS.get(code, code or "Без изменений")


def overrides(rec) -> list:
    return rec.get("step_overrides", []) if isinstance(rec, dict) else []


def is_meaningful(o: dict) -> bool:
    """Рекомендация что-то меняет: автоматизирующая технология или изменение времени."""
    return o.get("technology") not in NON_AUTO or any(
        k in o for k in ("processing_min", "processing_factor", "waiting_min", "waiting_factor"))


def default_tech(step: dict, o: dict) -> str:
    tech = o.get("technology") or ("manual" if step.get("automation_policy") == "manual_only" else "none")
    if step.get("automation_policy") == "manual_only" and tech not in NON_AUTO:
        tech = "manual"
    return tech


def eff_minutes(orig: float, mode: str, val: float, fac: float) -> float:
    """Значение To-Be: прямое значение ИЛИ orig × коэффициент (от исходного As-Is) ИЛИ без изменений."""
    if mode == MODES[1]:
        return val
    if mode == MODES[2]:
        return orig * fac
    return orig


def validate_scn(proc: dict, scn: dict) -> list:
    """Проверки сценария по TO_BE_RULES.md, которые можно сделать в форме."""
    errs = []
    for x in proc["steps"]:
        sid, pol, c = x["step_id"], x.get("automation_policy"), scn[x["step_id"]]
        changed = c["pmode"] != MODES[0] or c["wmode"] != MODES[0]
        new_work = eff_minutes(x["processing_min"], c["pmode"], c["pval"], c["pfac"])
        if pol == "manual_only" and (c["tech"] not in NON_AUTO or new_work < x["processing_min"] - 1e-9):
            errs.append(f"{sid}: для manual_only нельзя автоматизировать этап и сокращать активное время")
        if c["pmode"] != MODES[0] and not c["passm"].strip():
            errs.append(f"{sid}: укажите допущение для изменения активного времени")
        if c["wmode"] != MODES[0] and not c["wassm"].strip():
            errs.append(f"{sid}: укажите отдельное допущение для изменения ожидания")
        if pol == "human_review" and c["tech"] not in NON_AUTO and not c["hc"].strip():
            errs.append(f"{sid}: для human_review укажите, кто и как подтверждает результат")
        if (changed or c["tech"] != "none") and not c["rat"].strip():
            errs.append(f"{sid}: укажите обоснование")
    return errs


def build_payloads(proc: dict, scn: dict, volume, rate):
    """Входы для /calculate. Общий контекст объёма и ставки применяется к обоим состояниям;
    исходный снимок As-Is не изменяется. Формулы KPI считает бэкенд."""
    ctx = {"monthly_volume": volume, "hourly_cost_rub": rate}
    as_is = {**proc, **ctx}
    steps = []
    for x in proc["steps"]:
        c = scn[x["step_id"]]
        steps.append({**x,
                      "processing_min": eff_minutes(x["processing_min"], c["pmode"], c["pval"], c["pfac"]),
                      "waiting_min": eff_minutes(x["waiting_min"], c["wmode"], c["wval"], c["wfac"])})
    return as_is, {**as_is, "steps": steps}


def scenario_json(proc: dict, scn: dict, volume, rate) -> dict:
    """Сценарий в формате to_be.schema.json."""
    out = {"scenario_id": "USER", "process_id": proc["process_id"], "name": "Пользовательский сценарий To-Be",
           "step_overrides": []}
    ctx = {}
    if volume != proc.get("monthly_volume"):
        ctx["monthly_volume"] = int(volume)
    if rate != proc.get("hourly_cost_rub"):
        ctx["hourly_cost_rub"] = rate
    if ctx:
        out["comparison_context"] = ctx
    for x in proc["steps"]:
        c = scn[x["step_id"]]
        if c["tech"] == "none" and c["pmode"] == c["wmode"] == MODES[0]:
            continue
        o = {"step_id": x["step_id"], "technology": c["tech"], "rationale": c["rat"].strip() or "—"}
        for pre, mode, val, fac, assm in (("processing", c["pmode"], c["pval"], c["pfac"], c["passm"]),
                                          ("waiting", c["wmode"], c["wval"], c["wfac"], c["wassm"])):
            if mode == MODES[1]:
                o[f"{pre}_min"] = val
            elif mode == MODES[2]:
                o[f"{pre}_factor"] = fac
            if mode != MODES[0]:
                o[f"{pre}_assumption"] = assm.strip()
        if c["hc"].strip():
            o["human_control"] = c["hc"].strip()
        out["step_overrides"].append(o)
    return out


def post(path: str, payload, timeout: int = 120):
    r = requests.post(f"{BASE}/{path}", json=payload, timeout=timeout)
    r.raise_for_status()
    return r.json()


def flow(steps: list, base: dict, tech_by_id, fill: str, border: str) -> str:
    """Вертикальная схема; ручные этапы пунктиром, под ними пометка об ограничении."""
    out = ['digraph G{rankdir=TB;bgcolor="transparent";nodesep=0.4;ranksep=0.45;',
           f'node[shape=box,style="rounded,filled",fillcolor="{fill}",color="{border}",penwidth=1.4,'
           'fontname="Helvetica",fontsize=13,margin="0.22,0.14",width=3.4];',
           'edge[color="#444444",arrowsize=0.9,penwidth=1.4];']
    for st_ in steps:
        sid = st_["step_id"]
        b = base.get(sid, {})
        name = _html.escape(st_.get("name") or b.get("name") or "")
        role = _html.escape(st_.get("role") or b.get("role") or "")
        work, wait = round(st_.get("processing_min", 0), 2), round(st_.get("waiting_min", 0), 2)
        rows = (f'<FONT POINT-SIZE="15"><B>{sid.upper()} · {name}</B></FONT><BR/>{role}'
                f'<BR/>работа {work:g} мин  |  ожидание {wait:g} мин')
        if tech_by_id is not None:
            rows += f'<BR/><B>{_html.escape(tech_label(tech_by_id.get(sid)))}</B>'
        policy = st_.get("automation_policy") or b.get("automation_policy")
        if policy in POLICY_NOTE:
            rows += f'<BR/><I>{POLICY_NOTE[policy]}</I>'
        style = "rounded,filled,dashed" if policy == "manual_only" else "rounded,filled"
        out.append(f'"{sid}"[label=<{rows}>,style="{style}"];')
        out += [f'"{sid}"->"{n}";' for n in st_.get("next_steps", [])]
    return "".join(out) + "}"


# ───────── Показ рекомендаций ─────────
def step_name(sid: str, base: dict) -> str:
    return base.get(sid, {}).get("name", sid)


def facts_of(step: dict) -> str:
    lines = [f"- действие: `{step.get('action_type', '—')}`",
             f"- работа: **{step.get('processing_min', '—')}** мин, ожидание: **{step.get('waiting_min', '—')}** мин",
             f"- политика автоматизации: `{step.get('automation_policy', '—')}`"]
    if step.get("error_rate") is not None:
        lines.append(f"- доля ошибок: {step['error_rate']} (диагностика, в расчёт не входит)")
    return "\n".join(lines)


def change_text(o: dict, pre: str, label: str):
    if f"{pre}_factor" in o:
        f = o[f"{pre}_factor"]
        return f"{label}: ×{f} от As-Is ({'−' if f <= 1 else '+'}{abs(round((1 - f) * 100))} %)"
    if f"{pre}_min" in o:
        return f"{label}: {o[f'{pre}_min']} мин"
    return None


def show_rec(rec, base: dict):
    ov = overrides(rec)
    useful = [o for o in ov if is_meaningful(o)]
    if not useful:
        st.success("Существенных улучшений не требуется: изменений не предлагается.")
        for o in ov:
            st.caption(f"{step_name(o.get('step_id', ''), base)}: {o.get('rationale', '')}")
        return
    for i, o in enumerate(useful, 1):
        st.markdown(f"**{i}. {step_name(o.get('step_id', ''), base)}: {tech_label(o.get('technology'))}**")
        if o.get("rationale"):
            st.caption(o["rationale"])
        if o.get("human_control"):
            st.caption(f"Контроль человека: {o['human_control']}")
    st.caption("Рекомендации и значения To-Be — гипотезы, а не подтверждённый эффект.")


def show_rec_detail(rec, base: dict):
    ov = overrides(rec)
    if not ov:
        st.success("Существенных улучшений не требуется.")
        reason = next((rec[k] for k in ("summary", "rationale", "reason") if isinstance(rec, dict) and rec.get(k)), None)
        st.markdown(reason or "Бэкенд не предложил изменений. Ниже данные этапов, на которых основан вывод.")
        st.dataframe([{"Этап": x.get("name"), "Работа, мин": x.get("processing_min"),
                       "Ожидание, мин": x.get("waiting_min"), "Политика": x.get("automation_policy")}
                      for x in base.values()], hide_index=True, use_container_width=True)
        return
    if not any(is_meaningful(o) for o in ov):
        st.success("Существенных улучшений не требуется: автоматизация не предлагается.")
    st.markdown(f"Сценарий **{rec.get('scenario_id', '—')}** · {rec.get('name', '')}")
    if rec.get("mode"):
        st.caption(f"Режим анализа: {rec['mode']}")
    for o in ov:
        sid = o.get("step_id", "")
        with st.expander(f"{sid.upper()} · {step_name(sid, base)} → {tech_label(o.get('technology'))}"):
            c1, c2, c3 = st.columns(3)
            with c1:
                st.markdown("**Факты** (из входных данных)")
                if o.get("problem"):
                    st.markdown(f"Проблема: {o['problem']}")
                st.markdown(facts_of(base.get(sid, {})))
            with c2:
                st.markdown("**Предложение**")
                st.markdown(f"Технология: **{tech_label(o.get('technology'))}**")
                if o.get("rationale"):
                    st.markdown(f"Аргументы: {o['rationale']}")
                if o.get("human_control"):
                    st.markdown(f"Контроль человека: {o['human_control']}")
            with c3:
                st.markdown("**Допущения и ограничения**")
                for pre, label in (("processing", "Активное время"), ("waiting", "Ожидание")):
                    t = change_text(o, pre, label)
                    if t:
                        st.markdown(t)
                        assm = o.get(f"{pre}_assumption")
                        st.markdown(f"Допущение: {assm}" if assm else ":red[Допущение не указано]")
                for key, title in (("risk", "Риск"), ("limitations", "Ограничения")):
                    if o.get(key):
                        st.markdown(f"{title}: {o[key]}")
                st.caption("Статус эффекта: пользовательская гипотеза, не подтверждённый факт. "
                           "Сокращение ожидания не следует автоматически из сокращения работы.")
    with st.expander("Сырой JSON рекомендаций"):
        st.json(rec, expanded=2)


# ───────── session_state ─────────
s = st.session_state


def clear_scn():
    for k in [k for k in s.keys() if k.startswith(SCN_PREFIXES)]:
        del s[k]


def restore_context():
    s.volume, s.rate = s.proc["monthly_volume"], s.proc["hourly_cost_rub"]


def set_process(proc: dict):
    s.proc = proc
    s.error = None
    s.volume = proc.get("monthly_volume", 1000)
    s.rate = proc.get("hourly_cost_rub", 1200)


def on_upload():
    f = s.upload
    if f is None:
        return
    try:
        set_process(json.loads(f.getvalue()))
    except json.JSONDecodeError as ex:
        s.proc = None
        s.error = f"Некорректный JSON: строка {ex.lineno}, символ {ex.colno} — {ex.msg}"


for k_, v_ in {"proc": None, "error": None, "validation": None, "sent_id": None,
               "otvet": None, "rec": None, "calc1": None, "calc2": None,
               "tech_by_id": None, "applied": None, "volume": 1000, "rate": 1200}.items():
    s.setdefault(k_, v_)

with st.sidebar:
    st.markdown("### Данные")
    up = st.file_uploader("JSON процесса", type="json", key="upload", on_change=on_upload)
    st.markdown("### Условия сравнения")
    st.caption("Объём и ставка применяются и к As-Is, и к To-Be.")
    st.number_input("Объём, заявок в месяц", 1, 10_000_000, step=100, key="volume")
    st.number_input("Стоимость часа, ₽", 1, 100_000, step=100, key="rate")
    recalc_clicked = st.button("Пересчитать", disabled=not s.otvet,
                               help="Пересчитывает KPI с текущими условиями и сценарием To-Be")
    if s.proc:
        st.button("Вернуть исходные объём и ставку", on_click=restore_context)
        st.button("Сбросить сценарий To-Be", on_click=clear_scn,
                  help="Возвращает предложение бэкенда; исходный As-Is не меняется")

# ───────── Запросы к бэкенду: один раз на файл, ДО отрисовки страницы ─────────
if up is None:
    s.sent_id = None          # файл убрали — можно отправить заново
else:
    file_id = (up.name, up.size)
    if file_id != s.sent_id:
        s.sent_id = file_id
        s.update(validation=None, otvet=None, rec=None, calc1=None, calc2=None, tech_by_id=None, applied=None)
        clear_scn()
        try:
            resp = requests.post(f"{BASE}/validate", data=up.getvalue(),
                                 headers={"Content-Type": "application/json"}, timeout=30)
            body = resp.json()
            if body.get("valid") is not True:
                msgs = body.get("errors") or body.get("message") or body
                msgs = msgs if isinstance(msgs, list) else [msgs]
                s.error = "Файл не прошёл валидацию:\n" + "\n".join(f"- {m}" for m in msgs)
            else:
                s.validation = True
                proc_in = s.proc
                with st.spinner("Анализируем процесс…"):
                    ai = post("AIAnalysis", proc_in)
                    s.otvet = ai["to_be"]
                    s.rec = ai.get("recommendations")
                    s.calc1 = post("calculate", proc_in)
                    s.calc2 = post("calculate", ai["to_be"])
                s.tech_by_id = {o.get("step_id"): o.get("technology") for o in overrides(s.rec)}
                s.applied = {"volume": proc_in.get("monthly_volume"), "rate": proc_in.get("hourly_cost_rub")}
        except requests.exceptions.RequestException as e:
            s.error = f"Ошибка запроса к бэкенду: {e}"
        except (ValueError, KeyError) as e:
            s.error = f"Неожиданный ответ бэкенда: {e!r}"

if s.error:
    st.error(s.error)
    st.stop()

if not (s.proc and s.otvet and s.calc1 and s.calc2):
    st.title("AI Process Architect")
    st.info("Загрузите JSON процесса в боковой панели")
    st.stop()

proc, to_be = s.proc, s.otvet
A, B = s.calc1, s.calc2
base = {x["step_id"]: x for x in proc.get("steps", [])}
n_links = sum(len(x.get("next_steps", [])) for x in proc.get("steps", []))
ap = s.applied
orig_ctx = (proc.get("monthly_volume"), proc.get("hourly_cost_rub"))

# ───────── Шапка ─────────
st.title(f"{proc.get('name', 'Процесс')}  ·  {proc.get('process_id', '')}")
st.caption(proc.get("description") or "Анализ, оптимизация и проектирование бизнес-процессов с помощью AI")

c1, c2, c3, c4 = st.columns(4)
with c1.container(border=True):
    st.metric("Объём в месяц", f"{fmt(ap['volume'])} заявок")
with c2.container(border=True):
    st.metric("Стоимость часа", f"{fmt(ap['rate'], 'rub')} ₽")
with c3.container(border=True):
    st.metric("Этапов", len(proc.get("steps", [])))
with c4.container(border=True):
    st.metric("Связей", n_links)

if (ap["volume"], ap["rate"]) != orig_ctx:
    st.info(f"Включены сценарные условия сравнения: объём {fmt(ap['volume'])} и ставка {fmt(ap['rate'], 'rub')} ₽ "
            f"применены к As-Is и To-Be. Исходные: {fmt(orig_ctx[0])} и {fmt(orig_ctx[1], 'rub')} ₽. "
            "Вернуть их можно в боковой панели.")
if (ap["volume"], ap["rate"]) != (s.volume, s.rate):
    st.warning("Условия изменены, показатели ниже ещё старые. Нажмите «Пересчитать» в боковой панели.")

# ───────── Ключевые показатели ─────────
with st.container(border=True):
    st.subheader("Ключевые показатели (As-Is → To-Be)")
    for col, (label, key, unit, kind) in zip(st.columns(5), KPI_ROWS):
        a, b = A.get(key), B.get(key)
        p = pct(a, b)
        with col:
            st.caption(label)
            st.markdown(f"##### {fmt(a, kind)} → {fmt(b, kind)}\u00a0{unit}")
            if p is None:
                st.markdown("—")
            elif p > 0:
                st.markdown(f":green[**↓\u00a0−{p}\u00a0%**]")
            elif p < 0:
                st.markdown(f":red[**↑\u00a0+{-p}\u00a0%**]")
            else:
                st.markdown("**без изменений**")


# ───────── Эффект ─────────
def diff(key):
    a, b = A.get(key), B.get(key)
    return None if a is None or b is None else a - b


with st.container(border=True):
    st.subheader("Потенциальный эффект (гипотеза)")
    for col, label, key, unit, kind in zip(
            st.columns(4), ("Активная работа", "Полный цикл", "Трудозатраты", "Валовая экономия"),
            ("activeMinutes", "fullTime", "hourMonth", "moneyMonth"),
            ("мин / заявку", "мин / заявку", "ч / мес", "₽ / мес"), ("min", "min", "hours", "rub")):
        with col:
            st.caption(label)
            st.markdown(f"##### :green[{fmt(diff(key), kind)}\u00a0{unit}]")
    st.caption("Валовая экономия трудозатрат считается до расходов на внедрение и сопровождение: это не ROI. "
               "Значения To-Be — пользовательские гипотезы, а не подтверждённый эффект.")

# ───────── Основная часть ─────────
tab1, tab2, tab3, tab4 = st.tabs(["Результаты анализа", "Сценарий To-Be", "Рекомендации (детально)",
                                  "Данные и методика"])

with tab1:
    col_a, col_b = st.columns(2)
    with col_a.container(border=True):
        st.subheader("Процесс As-Is")
        st.caption("Текущее состояние (исходный снимок не изменяется)")
        st.graphviz_chart(flow(proc["steps"], base, None, "#FDECEA", "#E07B72"))
    with col_b.container(border=True):
        st.subheader("Процесс To-Be")
        st.caption("Предлагаемое состояние: тот же граф, изменены параметры и технологии")
        st.graphviz_chart(flow(to_be["steps"], base, s.tech_by_id, "#E7F6EC", "#5BAE7A"))
    st.caption("Пунктир — ручной этап (manual_only), автоматизация запрещена.")

# --- Форма сценария To-Be: для каждого времени ЛИБО значение, ЛИБО коэффициент (от As-Is) ---
scn, ov_by_id = {}, {o.get("step_id"): o for o in overrides(s.rec)}
with tab2:
    st.markdown("Измените технологию и время этапов, затем нажмите **«Пересчитать»** в боковой панели. "
                "Граф и связи не меняются, исходный As-Is остаётся прежним.")
    for x in proc["steps"]:
        sid, pol = x["step_id"], x.get("automation_policy")
        o = ov_by_id.get(sid, {})
        with st.expander(f"{sid.upper()} · {x['name']}  ·  {pol}", expanded=False):
            if pol in POLICY_NOTE:
                st.caption(POLICY_NOTE[pol])
            techs = NON_AUTO if pol == "manual_only" else TECHS
            d_tech = default_tech(x, o)
            tech = st.selectbox("Технология", techs, index=techs.index(d_tech if d_tech in techs else techs[0]),
                                format_func=tech_label, key=f"tech_{sid}")
            cp, cw = st.columns(2)
            vals = {}
            for col, pre, label, orig, locked in ((cp, "p", "Активное время", x["processing_min"], pol == "manual_only"),
                                                  (cw, "w", "Ожидание", x["waiting_min"], False)):
                full = "processing" if pre == "p" else "waiting"
                d_mode = MODES[2] if f"{full}_factor" in o else MODES[1] if f"{full}_min" in o else MODES[0]
                if locked:
                    d_mode = MODES[0]
                with col:
                    st.markdown(f"**{label}** · As-Is: {orig} мин" + (" · не меняется (manual_only)" if locked else ""))
                    mode = st.radio("Режим", MODES, index=MODES.index(d_mode), horizontal=True,
                                    key=f"{pre}mode_{sid}", disabled=locked, label_visibility="collapsed")
                    val, fac, assm = orig, 1.0, ""
                    if mode == MODES[1]:
                        val = st.number_input("Новое значение, мин", min_value=0.0, step=0.5,
                                              value=float(o.get(f"{full}_min", orig)), key=f"{pre}val_{sid}")
                    elif mode == MODES[2]:
                        fac = st.number_input("Коэффициент (от As-Is)", min_value=0.0, step=0.05,
                                              value=float(o.get(f"{full}_factor", 1.0)), key=f"{pre}fac_{sid}")
                        st.caption(f"= {round(orig * fac, 2):g} мин")
                    if mode != MODES[0]:
                        assm = st.text_input("Допущение (обязательно)", value=o.get(f"{full}_assumption", ""),
                                             key=f"{pre}assm_{sid}")
                    vals.update({f"{pre}mode": mode, f"{pre}val": val, f"{pre}fac": fac, f"{pre}assm": assm})
            hc = ""
            if pol == "human_review" or tech not in NON_AUTO:
                hc = st.text_input("Контроль человека" + (" (обязательно для human_review)" if pol == "human_review" else ""),
                                   value=o.get("human_control", ""), key=f"hc_{sid}")
            rat = st.text_input("Обоснование",
                                value=o.get("rationale", "Этап выполняется человеком, автоматизация не предлагается."
                                            if pol == "manual_only" else ""), key=f"rat_{sid}")
            scn[sid] = {"tech": tech, "hc": hc, "rat": rat, **vals}

    errs = validate_scn(proc, scn)
    if errs:
        st.warning("Чтобы пересчитать сценарий, исправьте:\n" + "\n".join(f"- {e}" for e in errs))
    st.download_button("Скачать сценарий To-Be (JSON)", disabled=bool(errs), mime="application/json",
                       data=json.dumps(scenario_json(proc, scn, s.volume, s.rate), ensure_ascii=False, indent=2),
                       file_name=f"{proc['process_id']}_to_be_scenario.json")

with tab3:
    show_rec_detail(s.rec, base)

with tab4:
    st.success("Валидация на бэкенде пройдена")
    st.markdown(f"Распознано: **{len(proc.get('steps', []))}** этапов, **{n_links}** связей.")
    st.dataframe([{"ID": x["step_id"], "Этап": x.get("name"), "Роль": x.get("role"), "Тип": x.get("action_type"),
                   "Работа, мин": x.get("processing_min"), "Ожидание, мин": x.get("waiting_min"),
                   "Ошибки": x.get("error_rate"), "Политика": x.get("automation_policy"),
                   "Следующие": ", ".join(x.get("next_steps", [])) or "—"}
                  for x in proc.get("steps", [])], hide_index=True, use_container_width=True)
    with st.expander("Методика расчёта (CALCULATION_RULES)", expanded=True):
        st.markdown("""
- `active = Σ processing_min`, `waiting = Σ waiting_min`, `cycle = active + waiting`
- `labor_hours = объём × active / 60`, `labor_cost = labor_hours × ставка`
- To-Be: те же формулы; для времени этапа **либо** прямое значение, **либо** коэффициент от исходного As-Is, не оба
- `сокращение, % = (As-Is − To-Be) / As-Is × 100`, если As-Is > 0
- `error_rate` в формулы не входит, это диагностика
- стоимость — условная **валовая экономия трудозатрат**, не ROI; сокращение ожидания — отдельное допущение
- минуты и часы показаны до 1 знака, рубли без копеек
""")
    with st.expander("Исходный JSON"):
        st.json(proc, expanded=2)

col_chart, col_rec = st.columns(2)
with col_chart.container(border=True):
    st.subheader("Сравнение ключевых показателей")
    keys = ["activeMinutes", "waitingMinutes", "fullTime"]
    cmp_df = pd.DataFrame({"As-Is": [A.get(k, 0) for k in keys], "To-Be": [B.get(k, 0) for k in keys]},
                          index=["Активное время (мин)", "Время ожидания (мин)", "Полный цикл (мин)"])
    try:
        st.bar_chart(cmp_df, stack=False)   # столбцы рядом (Streamlit ≥ 1.45)
    except TypeError:
        st.bar_chart(cmp_df)
with col_rec.container(border=True):
    st.subheader("Основные рекомендации AI")
    show_rec(s.rec, base)

# ───────── Пересчёт (после отрисовки формы, затем перезапуск страницы) ─────────
if recalc_clicked:
    if errs:
        st.error("Пересчёт не выполнен: исправьте замечания на вкладке «Сценарий To-Be».")
    else:
        as_is_in, to_be_in = build_payloads(proc, scn, s.volume, s.rate)
        try:
            with st.spinner("Пересчитываем…"):
                s.calc1, s.calc2 = post("calculate", as_is_in), post("calculate", to_be_in)
            s.otvet, s.tech_by_id = to_be_in, {sid: c["tech"] for sid, c in scn.items()}
            s.applied = {"volume": s.volume, "rate": s.rate}
            st.rerun()
        except requests.exceptions.RequestException as e:
            st.error(f"Ошибка пересчёта: {e}")

with st.expander("Отладка: session_state"):
    st.write(dict(st.session_state))