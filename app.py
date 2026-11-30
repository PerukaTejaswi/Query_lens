
import os
import streamlit as st
import pandas as pd

from databricks import sql
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config

# ----------------------------------
# APP CONFIGURATION
# ----------------------------------

st.set_page_config(
    page_title="QueryLens",
    page_icon="🔍",
    layout="wide"
)

st.title("🔍 QueryLens")
st.subheader("SQL Performance Intelligence Platform")

# ----------------------------------
# DATABRICKS CONNECTION
# ----------------------------------

cfg = Config()
workspace_client = WorkspaceClient()

warehouse_id = os.getenv("SQL_WAREHOUSE_ID")
genie_space_id = os.getenv("GENIE_SPACE_ID")

def get_connection():
    return sql.connect(
        server_hostname=cfg.host.replace("https://", ""),
        http_path=f"/sql/1.0/warehouses/{warehouse_id}",
        credentials_provider=lambda: cfg.authenticate
    )

def run_sql(query):
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query)
            return cursor.fetchall_arrow().to_pandas()

# ----------------------------------
# LOAD DASHBOARD DATA
# ----------------------------------

@st.cache_data(ttl=60)
def load_kpis():
    return run_sql("""
        SELECT
            COUNT(*) AS total_queries,
            ROUND(AVG(execution_duration_sec), 2)
                AS avg_execution_time,
            SUM(CASE WHEN execution_status = 'FAILED'
                THEN 1 ELSE 0 END) AS failed_queries,
            ROUND(SUM(data_scanned_gb), 2)
                AS total_data_scanned
        FROM main.querylens.gold_query_performance
    """)

kpi = load_kpis()

# ----------------------------------
# KPI DASHBOARD
# ----------------------------------

st.markdown("## Platform Overview")

c1, c2, c3, c4 = st.columns(4)

c1.metric("Total Queries", int(kpi.iloc[0]["total_queries"]))

c2.metric(
    "Avg Execution (sec)",
    float(kpi.iloc[0]["avg_execution_time"])
)

c3.metric(
    "Failed Queries",
    int(kpi.iloc[0]["failed_queries"])
)

c4.metric(
    "Data Scanned (GB)",
    float(kpi.iloc[0]["total_data_scanned"])
)

st.divider()

# ----------------------------------
# TABS
# ----------------------------------

tab1, tab2, tab3, tab4 = st.tabs([
    "Slow Queries",
    "Expensive Queries",
    "User Performance",
    "Warehouse Performance"
])

with tab1:
    st.subheader("Top 10 Slowest Queries")

    df = run_sql("""
        SELECT
            query_id,
            user_name,
            warehouse_name,
            execution_duration_sec,
            data_scanned_gb,
            execution_status
        FROM main.querylens.gold_query_performance
        ORDER BY execution_duration_sec DESC
        LIMIT 10
    """)

    st.dataframe(df, use_container_width=True)

with tab2:
    st.subheader("Expensive Query Analysis")

    df = run_sql("""
        SELECT
            query_id,
            user_name,
            execution_duration_sec,
            data_scanned_gb,
            spill_bytes,
            performance_category
        FROM main.querylens.gold_expensive_queries
        ORDER BY data_scanned_gb DESC
        LIMIT 20
    """)

    st.dataframe(df, use_container_width=True)

with tab3:
    st.subheader("User Performance")

    df = run_sql("""
        SELECT *
        FROM main.querylens.gold_user_performance
        ORDER BY total_execution_time_sec DESC
    """)

    st.dataframe(df, use_container_width=True)

    st.bar_chart(
        df.set_index("user_name")["total_execution_time_sec"]
    )

with tab4:
    st.subheader("Warehouse Performance")

    df = run_sql("""
        SELECT *
        FROM main.querylens.gold_warehouse_performance
        ORDER BY avg_execution_time_sec DESC
    """)

    st.dataframe(df, use_container_width=True)

    st.bar_chart(
        df.set_index("warehouse_name")["avg_execution_time_sec"]
    )

# ----------------------------------
# GENIE CHAT
# ----------------------------------

st.divider()

st.markdown("## 💬 Ask QueryLens")

st.caption(
    "Ask questions about SQL execution, data scanning, "
    "expensive queries, users, and warehouse performance."
)

if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = None

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

for item in st.session_state.chat_history:
    with st.chat_message(item["role"]):
        st.markdown(item["content"])

question = st.chat_input(
    "Example: Which are the top 10 slowest SQL queries?"
)

if question:

    st.session_state.chat_history.append({
        "role": "user",
        "content": question
    })

    with st.chat_message("user"):
        st.markdown(question)

    try:
        with st.chat_message("assistant"):

            with st.spinner("QueryLens is analyzing your question..."):

                if st.session_state.conversation_id is None:

                    response = (
                        workspace_client.genie
                        .start_conversation_and_wait(
                            space_id=genie_space_id,
                            content=question
                        )
                    )

                    st.session_state.conversation_id = (
                        response.conversation_id
                    )

                else:

                    response = (
                        workspace_client.genie
                        .create_message_and_wait(
                            space_id=genie_space_id,
                            conversation_id=(
                                st.session_state.conversation_id
                            ),
                            content=question
                        )
                    )

                answer_parts = []

                for attachment in response.attachments or []:
                    if attachment.text and attachment.text.content:
                        answer_parts.append(
                            attachment.text.content
                        )

                answer = "\n\n".join(answer_parts)

                if not answer:
                    answer = (
                        "Genie returned a response, but no text "
                        "attachment was available. Check the "
                        "Genie conversation for the full result."
                    )

                st.markdown(answer)

                st.session_state.chat_history.append({
                    "role": "assistant",
                    "content": answer
                })

    except Exception as e:
        st.error(f"Unable to process your question: {e}")
