// Loaded into the agent's browser by Playwright MCP (--init-page). It keeps the page on the application's
// own site (R-S38): a move to another host is answered here, so no request leaves this machine. The small
// page it gives has the other address, and Snapshot then stops the step (R-S03). Scripts, styles and
// pictures from other hosts still load: the shop needs them. A redirect sent by the shop's own server is
// not seen here; R-S03 still catches it afterwards.
const done = new WeakSet();

exports.default = async ({ page }) => {
  const context = page.context();
  if (done.has(context)) return;
  done.add(context);
  const home = new URL(process.env.AGENT_SITE).host;
  await context.route(
    (url) => /^https?:$/.test(url.protocol) && url.host !== home,
    async (route) => {
      const request = route.request();
      const leaves = request.isNavigationRequest() && request.frame().parentFrame() === null;
      if (!leaves) return route.fallback();
      return route.fulfill({ contentType: 'text/html', body: '<title>Blocked by the agent</title>' });
    });
};
