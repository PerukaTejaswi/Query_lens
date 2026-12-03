
import os
import pandas as pd
import streamlit as st
import plotly.express as px

from databricks.sdk import WorkspaceClient
from databricks import sql
from databricks.sdk.core import Config


# --------------------------------------------------
# 1. PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="QueryLens | SQL Workload Intelligence",
    page_icon="🔍",
    layout="wide"
)

st.title("🔍 QueryLens")
st.subheader("AI-Powered SQL Workload Intelligence Agent")

st.markdown(
    "Analyze SQL workload patterns, performance regressions, "
    "resource consumption, and optimization priorities."
)


# --------------------------------------------------
# 2. DATABASE CONNECTION
# --------------------------------------------------

def get_connection():

    warehouse_id = os.getenv("DATABRICKS_WAREHOUSE_ID")

    if not warehouse_id:
        raise ValueError(
            "SQL Warehouse resource is not configured. "
            "Add a resource with the key sql-warehouse."
        )

    config = Config()

    return sql.connect(
        server_hostname=config.host.replace("https://", "").rstrip("/"),
        http_path=f"/sql/1.0/warehouses/{warehouse_id}",
        credentials_provider=lambda: config.authenticate
    )


# --------------------------------------------------
# 3. READ DATA FROM GOLD TABLES
# --------------------------------------------------

@st.cache_data(ttl=300)
def load_table(table_name):

    allowed_tables = {
        "gold_query_performance",
        "gold_workload_patterns",
        "gold_query_regressions",
        "gold_user_workload_attribution",
        "gold_warehouse_workload_attribution",
        "gold_optimization_priority",
        "gold_daily_query_trends",
        "gold_expensive_queries",
        "gold_user_performance",
        "gold_warehouse_performance"
    }

    if table_name not in allowed_tables:
        raise ValueError("Table is not allowed.")

    connection = get_connection()

    try:
        with connection.cursor() as cursor:

            cursor.execute(
                f"SELECT * FROM workspace.querylens.{table_name} LIMIT 5000"
            )

            columns = [column[0] for column in cursor.description]
            rows = cursor.fetchall()

            return pd.DataFrame(rows, columns=columns)

    finally:
        connection.close()


@st.cache_data(ttl=300)
def load_overview_metrics():

    connection = get_connection()

    query = """
        SELECT
            COUNT(*) AS total_queries,
            ROUND(AVG(execution_duration_sec), 2)
                AS avg_execution_duration_sec,
            ROUND(SUM(data_scanned_gb), 2)
                AS total_data_scanned_gb,
            COUNT(DISTINCT user_id) AS total_users
        FROM workspace.querylens.gold_query_performance
    """

    try:
        with connection.cursor() as cursor:
            cursor.execute(query)
            columns = [column[0] for column in cursor.description]
            rows = cursor.fetchall()

            return pd.DataFrame(rows, columns=columns)

    finally:
        connection.close()


# --------------------------------------------------
# 4. HELPER FUNCTIONS
# --------------------------------------------------

def show_table(table_name, title):

    st.subheader(title)

    try:
        df = load_table(table_name)

        if df.empty:
            st.info("No records found.")
        else:
            st.caption(f"Records displayed: {len(df)}")
            st.dataframe(
                df,
                use_container_width=True,
                hide_index=True
            )

    except Exception as error:
        st.error(f"Unable to load {table_name}: {error}")


def find_column(df, possible_names):

    for name in possible_names:
        if name in df.columns:
            return name

    return None


# --------------------------------------------------
# 5. SIDEBAR NAVIGATION
# --------------------------------------------------

st.sidebar.title("QueryLens Navigation")

page = st.sidebar.radio(
    "Select a page",
    [
        "Overview",
        "Workload Patterns",
        "Query Regressions",
        "User Intelligence",
        "Warehouse Intelligence",
        "Optimization Priorities",
        "Genie Assistant"
    ]
)


# --------------------------------------------------
# 6. OVERVIEW DASHBOARD
# --------------------------------------------------

if page == "Overview":

    st.header("Workload Overview")

    try:
        metrics = load_overview_metrics()

        if not metrics.empty:

            row = metrics.iloc[0]

            col1, col2, col3, col4 = st.columns(4)

            col1.metric(
                "Total SQL execution records",
                f"{int(row['total_queries']):,}"
            )

            col2.metric(
                "Avg Execution Time",
                f"{row['avg_execution_duration_sec']} sec"
            )

            col3.metric(
                "Data Scanned",
                f"{row['total_data_scanned_gb']:,.2f} GB"
            )

            col4.metric(
                "Active Users",
                f"{int(row['total_users']):,}"
            )

    except Exception as error:
        st.error(f"Unable to load overview metrics: {error}")

    st.divider()

    st.subheader("Daily Query Execution Trend")

    try:
        df = load_table("gold_query_performance")

        if not df.empty:

            df["execution_date"] = pd.to_datetime(
                df["execution_date"]
            )

            daily = (
                df.groupby("execution_date")
                .agg(
                    total_queries=("query_id", "count"),
                    avg_duration=("execution_duration_sec", "mean")
                )
                .reset_index()
            )

            fig = px.line(
                daily,
                x="execution_date",
                y="total_queries",
                markers=True,
                title="Daily Query Volume"
            )

            st.plotly_chart(fig, use_container_width=True)

    except Exception as error:
        st.error(f"Unable to load query trends: {error}")


# --------------------------------------------------
# 7. WORKLOAD PATTERNS
# --------------------------------------------------

elif page == "Workload Patterns":

    st.header("SQL Workload Pattern Intelligence")

    try:
        df = load_table("gold_workload_patterns")

        if not df.empty:

            col1, col2 = st.columns(2)

            col1.metric("Distinct Patterns", len(df))

            executions_col = find_column(
                df, ["total_executions"]
            )

            if executions_col:
                col2.metric(
                    "Total Executions",
                    f"{int(df[executions_col].sum()):,}"
                )

            duration_col = find_column(
                df,
                ["total_execution_duration_sec",
                 "total_execution_duration"]
            )

            if duration_col:
                chart_data = df.nlargest(10, duration_col)

                fig = px.bar(
                    chart_data,
                    x="representative_query",
                    y=duration_col,
                    title="Top SQL Patterns by Total Execution Time"
                )

                fig.update_layout(xaxis_tickangle=-35)

                st.plotly_chart(
                    fig,
                    use_container_width=True
                )

            st.dataframe(
                df,
                use_container_width=True,
                hide_index=True
            )

    except Exception as error:
        st.error(f"Unable to load workload patterns: {error}")


# --------------------------------------------------
# 8. QUERY REGRESSIONS
# --------------------------------------------------

elif page == "Query Regressions":

    st.header("SQL Query Regression Analysis")

    try:
        df = load_table("gold_query_regressions")

        if not df.empty:

            status_col = find_column(
                df,
                ["regression_status", "performance_status",
                 "status"]
            )

            if status_col:

                st.subheader("Regression Status Summary")

                summary = (
                    df[status_col]
                    .value_counts()
                    .reset_index()
                )

                summary.columns = ["Status", "Count"]

                fig = px.bar(
                    summary,
                    x="Status",
                    y="Count",
                    title="Query Pattern Regression Summary"
                )

                st.plotly_chart(
                    fig,
                    use_container_width=True
                )

            st.dataframe(
                df,
                use_container_width=True,
                hide_index=True
            )

    except Exception as error:
        st.error(f"Unable to load regressions: {error}")


# --------------------------------------------------
# 9. USER INTELLIGENCE
# --------------------------------------------------

elif page == "User Intelligence":

    st.header("User Workload Intelligence")

    show_table(
        "gold_user_workload_attribution",
        "Workload Consumption by User"
    )


# --------------------------------------------------
# 10. WAREHOUSE INTELLIGENCE
# --------------------------------------------------

elif page == "Warehouse Intelligence":

    st.header("Warehouse Workload Intelligence")

    show_table(
        "gold_warehouse_workload_attribution",
        "Workload Consumption by Warehouse"
    )


# --------------------------------------------------
# 11. OPTIMIZATION PRIORITIES
# --------------------------------------------------

elif page == "Optimization Priorities":

    st.header("SQL Optimization Priority Engine")

    try:
        df = load_table("gold_optimization_priority")

        if not df.empty:

            score_col = find_column(
                df,
                ["optimization_priority_score",
                 "priority_score",
                 "final_priority_score"]
            )

            if score_col:

                avg_score = pd.to_numeric(
                    df[score_col],
                    errors="coerce"
                ).mean()

                st.metric(
                    "Average Optimization Priority Score",
                    f"{avg_score:.2f}"
                )

                fig = px.bar(
                    df,
                    x="representative_query",
                    y=score_col,
                    title="Optimization Priority Scores"
                )

                fig.update_layout(xaxis_tickangle=-35)

                st.plotly_chart(
                    fig,
                    use_container_width=True
                )

            st.dataframe(
                df,
                use_container_width=True,
                hide_index=True
            )

    except Exception as error:
        st.error(f"Unable to load optimization priorities: {error}")


# --------------------------------------------------

# --------------------------------------------------
# 12. GENIE ASSISTANT - LIVE GENIE INTEGRATION
# --------------------------------------------------



elif page == "Genie Assistant":

    st.header("QueryLens Genie Assistant")

    st.markdown(
        "Ask questions about SQL workload patterns, "
        "performance regressions, resource consumption "
        "and optimization priorities."
    )

    space_id = os.getenv("GENIE_SPACE_ID")

    if not space_id:
        st.error(
            "Genie Space ID is missing. "
            "Check the genie-space resource in app.yaml."
        )
    else:

        # Initialize Genie conversation history
        if "genie_conversation_id" not in st.session_state:
            st.session_state.genie_conversation_id = None

        if "genie_messages" not in st.session_state:
            st.session_state.genie_messages = []

        # Suggested questions
        st.subheader("Try asking")

        suggestions = [
            "Which query patterns have regressed?",
            "Which users consume the most execution time?",
            "Show the top five SQL patterns by optimization priority score.",
            "Which warehouses scan the largest amount of data?"
        ]

        for question in suggestions:
            if st.button(question, key="suggest_" + str(suggestions.index(question))):
                st.session_state.pending_genie_question = question

        st.divider()

        # Display conversation history
        for message in st.session_state.genie_messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        # User input
        user_question = st.chat_input(
            "Ask QueryLens a question..."
        )

        if "pending_genie_question" in st.session_state:
            user_question = st.session_state.pop(
                "pending_genie_question"
            )

        if user_question:

            st.session_state.genie_messages.append({
                "role": "user",
                "content": user_question
            })

            with st.chat_message("user"):
                st.markdown(user_question)

            with st.chat_message("assistant"):

                with st.spinner("QueryLens is analyzing your question..."):

                    try:
                        workspace_client = WorkspaceClient()

                        if st.session_state.genie_conversation_id is None:

                            response = (
                                workspace_client.genie
                                .start_conversation_and_wait(
                                    space_id=space_id,
                                    content=user_question
                                )
                            )

                            st.session_state.genie_conversation_id = (
                                response.conversation_id
                            )

                        else:

                            response = (
                                workspace_client.genie
                                .create_message_and_wait(
                                    space_id=space_id,
                                    conversation_id=(
                                        st.session_state.genie_conversation_id
                                    ),
                                    content=user_question
                                )
                            )

                        # Extract Genie response text
                        answer_parts = []

                        for attachment in (response.attachments or []):

                            if attachment.text and attachment.text.content:
                                answer_parts.append(
                                    attachment.text.content
                                )

                        answer = "\n\n".join(answer_parts)

                        if not answer:
                            answer = (
                                "Genie processed the request, "
                                "but did not return a text attachment. "
                                "Check the Genie response or logs."
                            )

                        st.markdown(answer)

                        st.session_state.genie_messages.append({
                            "role": "assistant",
                            "content": answer
                        })

                    except Exception as error:

                        error_message = (
                            f"Unable to get a Genie response: {error}"
                        )

                        st.error(error_message)

                        st.session_state.genie_messages.append({
                            "role": "assistant",
                            "content": error_message
                        })

        if st.button("Start New Conversation"):

            st.session_state.genie_conversation_id = None
            st.session_state.genie_messages = []

            st.rerun()



# --------------------------------------------------
# 13. FOOTER
# --------------------------------------------------

st.divider()

st.caption(
    "QueryLens | SQL Workload Intelligence | "
    "Powered by Databricks"
)
