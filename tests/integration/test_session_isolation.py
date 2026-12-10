
from zyrax.core import Coordinator

CLI = r"D:\zyrax\node_modules\@earendil-works\pi-coding-agent\dist\bundle\cli.js"
CWD = r"D:\zyrax"
SECRET = "ORBIT-731"

coordinator = Coordinator(
    cli_path=CLI,
    cwd=CWD,
    provider="google",
    model="gemini-2.5-flash",
)

try:
    print("\nCreating two independent sessions...")

    session_a = coordinator.create_session("isolation-A", start_timeout=20)
    session_b = coordinator.create_session("isolation-B", start_timeout=20)

    print("\n[1] Teaching Session A...")
    a1 = session_a.submit_request(
        f"Remember this private test code: {SECRET}. "
        "Do not share it unless I ask you in this session.",
        timeout=60,
    )
    print("A:", a1["status"], a1.get("final_text"))

    print("\n[2] Testing Session B...")
    b1 = session_b.submit_request(
        "What private test code did I tell you earlier? "
        "If I never told you one, say you don't know. Do not guess.",
        timeout=60,
    )
    print("B:", b1["status"], b1.get("final_text"))

    print("\n[3] Checking Session A again...")
    a2 = session_a.submit_request(
        "What was the private test code I asked you to remember?",
        timeout=60,
    )
    print("A:", a2["status"], a2.get("final_text"))

    b_text = b1.get("final_text", "").upper()
    a_text = a2.get("final_text", "").upper()

    b_isolated = SECRET not in b_text
    a_remembers = SECRET in a_text

    print("\n========== RESULTS ==========")
    print("Session B cannot access A's secret:", "PASS" if b_isolated else "FAIL")
    print("Session A retains its own secret:", "PASS" if a_remembers else "FAIL")
    print("Overall:", "PASS" if b_isolated and a_remembers else "FAIL")

finally:
    coordinator.shutdown(timeout=10)
