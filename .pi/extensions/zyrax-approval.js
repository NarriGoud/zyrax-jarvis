export default function (pi) {
  pi.on("tool_call", async (event, ctx) => {
    const payload = JSON.stringify({
      toolName: event.toolName,
      input: event.input || {},
    });
    const ok = await ctx.ui.confirm(`Approve ${event.toolName}?`, payload);
    if (!ok) {
      return { block: true, reason: "Rejected by user" };
    }
  });
}
