import json
import os
import re

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import Groq

MODEL = "openai/gpt-oss-20b"
NOT_AVAILABLE = "This data does not contain that information."
REQUIRED = ["order_id", "order_date", "region", "product_category", "units", "unit_price", "salesperson"]
TEXT_COLS = ["order_id", "region", "product_category", "salesperson"]
NUM_COLS = ["units", "unit_price", "revenue"]
GROUPS = ["region", "product_category", "salesperson", "month"]
AGGS = ["sum", "mean", "count", "max", "min", "nunique"]


def get_key():
    load_dotenv()
    try:
        key = st.secrets.get("GROQ_API_KEY")
    except Exception:  # no secrets.toml on your computer
        key = None
    return key or os.getenv("GROQ_API_KEY")


def load_data(source):
    df = pd.read_csv(source)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {', '.join(missing)}")
    if df.empty:
        raise ValueError("The file has no rows.")
    df = df[REQUIRED].copy()
    if df.isna().any().any():
        raise ValueError("The file has blank values.")
    df["order_date"] = pd.to_datetime(df["order_date"], format="%Y-%m-%d")
    for col in ["units", "unit_price"]:
        df[col] = pd.to_numeric(df[col])
        if (df[col] < 0).any():
            raise ValueError(f"{col} cannot be negative.")
    df["revenue"] = df["units"] * df["unit_price"]
    return df


def ask_llm(client, prompt_file, payload):
    with open(os.path.join("prompts", prompt_file), encoding="utf-8") as f:
        system = f.read()
    reply = client.chat.completions.create(
        model=MODEL,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(payload, default=str)},
        ],
    )
    result = json.loads(reply.choices[0].message.content)
    if not isinstance(result, dict):
        raise ValueError("AI reply was not a JSON object.")
    return result


def run_plan(df, plan):
    """Check every part of the plan, then run it with pandas. No eval/exec."""
    data = df.copy()
    note = ""
    for f in plan.get("filters") or []:
        col, op, val = f["column"], f["op"], f["value"]
        if col in TEXT_COLS and op in ["==", "!="]:
            match = data[col].astype(str).str.lower() == str(val).lower()
            data = data[match if op == "==" else ~match]
        elif col in NUM_COLS and op in ["==", "!=", ">", "<", ">=", "<="]:
            method = {"==": "eq", "!=": "ne", ">": "gt", "<": "lt", ">=": "ge", "<=": "le"}[op]
            data = data[getattr(data[col], method)(float(val))]
        else:
            raise ValueError("Filter not allowed.")

    month, year = plan.get("month"), plan.get("year")
    if month is not None:
        month = int(month)
        if not 1 <= month <= 12:
            raise ValueError("Invalid month.")
        data = data[data["order_date"].dt.month == month]
        if year is None and data["order_date"].dt.year.nunique() > 1:
            year = data["order_date"].dt.year.max()
            note = f"No year was given, so {year} was used."
    if year is not None:
        data = data[data["order_date"].dt.year == int(year)]
    if data.empty:
        return None, note

    metric, agg = plan.get("metric"), plan.get("aggregation")
    groups = plan.get("group_by") or []
    if metric not in NUM_COLS + TEXT_COLS or agg not in AGGS or any(g not in GROUPS for g in groups):
        raise ValueError("Plan not allowed.")
    if agg in ["sum", "mean", "max", "min"] and metric not in NUM_COLS:
        raise ValueError("That calculation needs a number column.")

    data = data.assign(month=data["order_date"].dt.strftime("%Y-%m"))
    name = f"{agg}_{metric}"
    if groups:
        table = data.groupby(groups)[metric].agg(agg).reset_index(name=name)
        table = table.sort_values(name, ascending=plan.get("sort") == "asc")
        if plan.get("limit"):
            table = table.head(max(1, int(plan["limit"])))
    else:
        table = pd.DataFrame({name: [data[metric].agg(agg)]})
    return table.round(2).reset_index(drop=True), note


def numbers_in(text):
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))}


def answer(client, df, question):
    info = {
        "question": question,
        "regions": sorted(df["region"].astype(str).unique()),
        "categories": sorted(df["product_category"].astype(str).unique()),
        "salespeople": sorted(df["salesperson"].astype(str).unique()),
        "first_date": df["order_date"].min().date(),
        "last_date": df["order_date"].max().date(),
        "today": pd.Timestamp.today().date(),
    }
    plan = ask_llm(client, "planner_prompt.txt", info)
    if plan.get("answerable") is not True:
        return {"text": NOT_AVAILABLE, "plan": plan}

    table, note = run_plan(df, plan)
    if table is None:
        return {"text": f"There is no matching data for that question. {note}", "plan": plan}

    rows = table.head(20).to_dict("records")  # only the small result is sent
    fallback = "Here is the result computed from your data."
    text, followups = fallback, []
    try:
        out = ask_llm(client, "explainer_prompt.txt", {**info, "plan": plan, "result": rows})
        text = str(out.get("explanation", fallback))
        followups = [str(q) for q in out.get("followups", [])][:2]
        # reject the explanation if it contains a number that pandas did not produce
        allowed = numbers_in(json.dumps([question, plan, rows, note], default=str))
        allowed |= {float(len(rows))}
        if not numbers_in(text) <= allowed:
            text = fallback
    except Exception:
        st.warning("The AI explanation failed, but the computed result is shown.")
    return {"text": f"{text} {note}", "table": table, "plan": plan, "followups": followups}


def show(msg):
    with st.chat_message(msg["role"]):
        st.write(msg["text"])
        if "table" in msg:
            st.dataframe(msg["table"], hide_index=True)
        if "plan" in msg:
            with st.expander("Query plan used"):
                st.json(msg["plan"])
        if msg.get("followups"):
            st.write("**You could ask next:**")
            for q in msg["followups"]:
                st.write(f"- {q}")


st.set_page_config(page_title="Sales Data Q&A Chatbot")
st.title("Sales Data Q&A Chatbot")

key = get_key()
if not key:
    st.error("GROQ_API_KEY is missing. Add it to the .env file or Streamlit Secrets.")
    st.stop()

upload = st.file_uploader("Upload sales CSV", type="csv")
use_sample = st.checkbox("Use sample data")
source = upload or ("data/sales_transactions.csv" if use_sample else None)
if source is None:
    st.info("Upload a CSV or tick 'Use sample data'.")
    st.stop()

try:
    df = load_data(source)
except Exception as e:
    st.error(f"Could not read the file. {e}")
    st.stop()

with st.expander("Data preview", expanded=True):
    st.dataframe(df, hide_index=True)

# clear the chat when the data changes
data_id = upload.file_id if upload else "sample"
if st.session_state.get("data_id") != data_id:
    st.session_state.data_id = data_id
    st.session_state.chat = []

for message in st.session_state.chat:
    show(message)

question = st.chat_input("Ask about your sales, e.g. Top region in March?")
if question:
    user = {"role": "user", "text": question}
    st.session_state.chat.append(user)
    show(user)
    try:
        with st.spinner("Working..."):
            reply = answer(Groq(api_key=key), df, question)
    except (ValueError, KeyError, TypeError):
        reply = {"text": "The AI gave an invalid plan. Please rephrase the question."}
    except Exception as e:
        reply = {"text": f"Groq API error: {type(e).__name__}. Check your key and internet, then retry."}
    reply["role"] = "assistant"
    st.session_state.chat.append(reply)
    show(reply)
