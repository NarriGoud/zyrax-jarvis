
from zyrax.core import Coordinator

CLI = r"D:\zyrax\node_modules\@earendil-works\pi-coding-agent\dist\bundle\cli.js"
CWD = r"D:\zyrax"

coordinator = Coordinator(
    cli_path=CLI,
    cwd=CWD,
    provider="google",
    model="gemini-2.5-flash",
)

try:
    session = coordinator.create_session(
        "tool-failure-recovery",
        start_timeout=20,
    )

    print("\n[1] Triggering a controlled tool failure...")

    failed = session.submit_request(
        "Use the read tool to read this exact file: "
        r"D:\zyrax\THIS_FILE_MUST_NOT_EXIST_847291.txt"
        ". Do not create the file. Report the actual tool error.",
        timeout=90,
    )

    events = failed.get("events", [])
    tool_starts = [
        e for e in events if e.get("type") == "tool_execution_start"
    ]
    tool_ends = [
        e for e in events if e.get("type") == "tool_execution_end"
    ]

    print("Request status:", failed.get("status"))
    print("Tool starts:", len(tool_starts))
    print("Tool ends:", len(tool_ends))
    print("Response:", failed.get("final_text"))
    print("Tool event details:")
    for event in tool_ends:
        print(event)

    print("\n[2] Checking session state...")
    idle_after_failure = session.is_idle()
    print("Session idle:", idle_after_failure)

    print("\n[3] Sending a normal request through the SAME session...")

    recovered = session.submit_request(
        "Reply with exactly: RECOVERY-SUCCESS",
        timeout=60,
    )

    print("Recovery status:", recovered.get("status"))
    print("Recovery response:", recovered.get("final_text"))

    recovery_ok = (
        recovered.get("status") == "completed"
        and "RECOVERY-SUCCESS" in recovered.get("final_text", "")
    )

    print("\n========== RESULTS ==========")
    print(
        "Actual tool execution:",
        "PASS" if tool_starts and tool_ends else "FAIL",
    )
    print(
        "Session returned to idle:",
        "PASS" if idle_after_failure else "FAIL",
    )
    print(
        "Subsequent request succeeded:",
        "PASS" if recovery_ok else "FAIL",
    )

    overall = bool(tool_starts and tool_ends and idle_after_failure and recovery_ok)
    print("Overall:", "PASS" if overall else "FAIL")

finally:
    coordinator.shutdown(timeout=10)
