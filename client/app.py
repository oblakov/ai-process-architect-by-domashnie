import json

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="AI Process Architect", layout="wide")

BASE = "http://localhost:8080/api/processes"

# название, ключ в ответе /calculate, единица
KPI_ROWS = [
    ("Активное время", "activeMinutes", "мин"),
    ("Время ожидания", "waitingMinutes", "мин"),
    ("Полный цикл", "fullTime", "мин"),
    ("Трудозатраты", "hourMonth", "ч/мес"),
    ("Стоимость", "moneyMonth", "₽/мес"),
]

TECH_LABELS = {  # коды технологий из step_overrides[].technology
    "rpa": "RPA",
    "rules_api": "Правила / API",
    "llm_assistant": "LLM-ассистент + проверка человеком",
    "ml_model": "ML-модель",
    "ocr_ai": "OCR + AI",
    "manual": "Ручной этап",
}


# ───────── session_state ─────────
def set_process(proc: dict):
    st.session_state.proc = proc
    st.session_state.error = None
    st.session_state.volume = proc.get("monthly_volume", 1000)
    st.session_state.rate = proc.get("hourly_cost_rub", 1200)


def on_upload():
    f = st.session_state.upload
    if f is None:
        return
    try:
        set_process(json.loads(f.getvalue()))
    except json.JSONDecodeError as ex:
        st.session_state.proc = None
        st.session_state.error = f"Некорректный JSON: строка {ex.lineno}, символ {ex.colno} — {ex.msg}"


for k, v in {"proc": None, "error": None, "validation": None, "sent_id": None,
             "otvet": None, "rec": None, "calc1": None, "calc2": None,
             "volume": 1000, "rate": 1200}.items():
    st.session_state.setdefault(k, v)

with st.sidebar:
    st.markdown("### Данные")
    up = st.file_uploader("JSON процесса", type="json", key="upload", on_change=on_upload)
    st.markdown("### Допущения")
    st.number_input("Объём, заявок в месяц", 1, 10_000_000, step=100, key="volume")
    st.number_input("Стоимость часа, ₽", 1, 100_000, step=100, key="rate")
    st.button("Пересчитать", disabled=True, help="Появится, когда будет эндпоинт пересчёта")


# ───────── Запросы к бэкенду: один раз на файл, ДО отрисовки страницы ─────────
def post(path: str, payload, timeout: int = 120):
    r = requests.post(f"{BASE}/{path}", json=payload, timeout=timeout)
    r.raise_for_status()
    return r.json()


if up is None:
    st.session_state.sent_id = None          # файл убрали — можно отправить заново
else:
    file_id = (up.name, up.size)
    if file_id != st.session_state.sent_id:
        st.session_state.sent_id = file_id
        st.session_state.update(validation=None, otvet=None, rec=None, calc1=None, calc2=None)
        try:
            resp = requests.post(f"{BASE}/validate", data=up.getvalue(),
                                 headers={"Content-Type": "application/json"}, timeout=30)
            body = resp.json()
            if body.get("valid") is not True:
                msgs = body.get("errors") or body.get("message") or body
                msgs = msgs if isinstance(msgs, list) else [msgs]
                st.session_state.error = "Файл не прошёл валидацию:\n" + "\n".join(f"- {m}" for m in msgs)
            else:
                st.session_state.validation = True
                proc_in = st.session_state.proc
                with st.spinner("Анализируем процесс…"):
                    ai = post("AIAnalysis", proc_in)
                    st.session_state.otvet = ai["to_be"]
                    st.session_state.rec = ai.get("recommendations")
                    st.session_state.calc1 = post("calculate", proc_in)
                    st.session_state.calc2 = post("calculate", ai["to_be"])
        except requests.exceptions.RequestException as e:
            st.session_state.error = f"Ошибка запроса к бэкенду: {e}"
        except (ValueError, KeyError) as e:
            st.session_state.error = f"Неожиданный ответ бэкенда: {e!r}"

if st.session_state.error:
    st.error(st.session_state.error)
    st.stop()

s = st.session_state
if not (s.proc and s.otvet and s.calc1 and s.calc2):
    st.title("AI Process Architect")
    st.info("Загрузите JSON процесса в боковой панели")
    st.stop()


# ───────── Вспомогательное ─────────
def fmt(x, d=0):
    return "—" if x is None else f"{x:,.{d}f}".replace(",", "\u00a0")


def pct(a, b):
    return round((1 - b / a) * 100) if a and b is not None else None


def tech_label(code):
    return TECH_LABELS.get(code, code or "Без изменений")


def overrides(rec) -> list:
    return rec.get("step_overrides", []) if isinstance(rec, dict) else []


def flow(steps: list, base: dict, tech_by_id: dict | None, fill: str) -> str:
    out = ['digraph G{rankdir=LR;bgcolor="transparent";nodesep=0.25;ranksep=0.3;',
           f'node[shape=box,style="rounded,filled",fillcolor="{fill}",fontname="Helvetica",fontsize=10,margin="0.12,0.08"];']
    for st_ in steps:
        sid = st_["step_id"]
        name = (st_.get("name") or base.get(sid, {}).get("name") or "").replace('"', "'")
        role = (st_.get("role") or base.get(sid, {}).get("role") or "").replace('"', "'")
        work, wait = round(st_.get("processing_min", 0), 1), round(st_.get("waiting_min", 0), 1)
        label = f"{sid} {name}\\n{role}\\nработа {work:g} | ожид. {wait:g}"
        if tech_by_id is not None:
            label += f"\\n{tech_label(tech_by_id.get(sid))}".replace('"', "'")
        out.append(f'"{sid}"[label="{label}"];')
        out += [f'"{sid}"->"{n}";' for n in st_.get("next_steps", [])]
    return "".join(out) + "}"


def step_name(sid: str, base: dict) -> str:
    return base.get(sid, {}).get("name", sid)


def show_rec(rec, base: dict):
    ov = overrides(rec)
    if not ov:
        st.caption("Рекомендаций нет")
        return
    for i, o in enumerate(ov, 1):
        st.markdown(f"**{i}. {step_name(o.get('step_id', ''), base)}: {tech_label(o.get('technology'))}**")
        if o.get("rationale"):
            st.caption(o["rationale"])
        if o.get("human_control"):
            st.caption(f"Контроль человека: {o['human_control']}")


def show_rec_detail(rec, base: dict):
    ov = overrides(rec)
    if not ov:
        st.caption("Рекомендаций нет")
        return
    st.markdown(f"Сценарий **{rec.get('scenario_id', '—')}** · {rec.get('name', '')}")
    for o in ov:
        sid = o.get("step_id", "")
        with st.expander(f"{sid} · {step_name(sid, base)} → {tech_label(o.get('technology'))}"):
            if o.get("rationale"):
                st.markdown(f"**Обоснование:** {o['rationale']}")
            f = o.get("processing_factor")
            if f is not None:
                st.markdown(f"**Коэффициент времени работы:** ×{f} (−{round((1 - f) * 100)} %)")
            if o.get("processing_assumption"):
                st.markdown(f"**Допущение (гипотеза, не факт):** {o['processing_assumption']}")
            if o.get("human_control"):
                st.markdown(f"**Контроль человека:** {o['human_control']}")
    with st.expander("Сырой JSON рекомендаций"):
        st.json(rec, expanded=2)


proc, to_be = s.proc, s.otvet
A, B = s.calc1, s.calc2
base = {x["step_id"]: x for x in proc.get("steps", [])}
tech_by_id = {o.get("step_id"): o.get("technology") for o in overrides(s.rec)}

# ───────── Шапка ─────────
st.title(f"{proc.get('name', 'Процесс')}  ·  {proc.get('process_id', '')}")
st.caption(proc.get("description") or "Анализ, оптимизация и проектирование бизнес-процессов с помощью AI")

c1, c2, c3 = st.columns(3)
with c1.container(border=True):
    st.metric("Объём в месяц", f"{fmt(s.volume)} заявок")
with c2.container(border=True):
    st.metric("Стоимость часа", f"{fmt(s.rate)} ₽")
with c3.container(border=True):
    st.metric("Этапов", len(proc.get("steps", [])))

# ───────── Ключевые показатели ─────────
with st.container(border=True):
    st.subheader("Ключевые показатели (As-Is → To-Be)")
    for col, (label, key, unit) in zip(st.columns(5), KPI_ROWS):
        a, b = A.get(key), B.get(key)
        p = pct(a, b)
        with col:
            st.caption(label)
            st.markdown(f"##### {fmt(a)} → {fmt(b)}\u00a0{unit}")
            if p is None:
                st.markdown("—")
            elif p > 0:
                st.markdown(f":green[**↓\u00a0−{p}\u00a0%**]")
            elif p < 0:
                st.markdown(f":red[**↑\u00a0+{-p}\u00a0%**]")
            else:
                st.markdown("**без изменений**")

# ───────── Основная часть ─────────
left, right = st.columns([3, 2])

with left:
    tab1, tab2, tab3 = st.tabs(["Результаты анализа", "To-Be (JSON)", "Рекомендации (детально)"])
    with tab1:
        with st.container(border=True):
            st.subheader("Процесс As-Is (текущее состояние)")
            st.graphviz_chart(flow(proc["steps"], base, None, "#FDECEA"), use_container_width=True)
        with st.container(border=True):
            st.subheader("Процесс To-Be (предлагаемое состояние)")
            st.graphviz_chart(flow(to_be["steps"], base, tech_by_id, "#E7F6EC"), use_container_width=True)
        with st.container(border=True):
            st.subheader("Итоговое заключение")
            st.caption("Пока пусто")
    with tab2:
        st.json(to_be, expanded=2)
    with tab3:
        show_rec_detail(s.rec, base)

with right:
    with st.container(border=True):
        st.subheader("Сравнение ключевых показателей")
        keys = ["activeMinutes", "waitingMinutes", "fullTime"]
        df = pd.DataFrame({"As-Is": [A.get(k, 0) for k in keys], "To-Be": [B.get(k, 0) for k in keys]},
                          index=["Активное время (мин)", "Время ожидания (мин)", "Полный цикл (мин)"])
        try:
            st.bar_chart(df, stack=False)   # столбцы рядом (Streamlit ≥ 1.45)
        except TypeError:
            st.bar_chart(df)
    with st.container(border=True):
        st.subheader("Основные рекомендации AI")
        show_rec(s.rec, base)

with st.expander("Отладка: session_state"):
    st.write(dict(st.session_state))    