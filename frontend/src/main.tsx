
import { createRoot } from "react-dom/client";
import "./index.css";

const rootElement = document.getElementById("root");

if (!rootElement) {
  throw new Error("Root element #root was not found in index.html");
}

rootElement.innerHTML = `
  <div style="min-height:100vh;display:flex;align-items:center;justify-content:center;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#0f172a;background:#f8fafc;">
    <div style="text-align:center;padding:24px;">
      <h1 style="font-size:20px;font-weight:700;margin:0 0 8px 0;">Starting VIGIL...</h1>
      <p style="margin:0;opacity:.8;">Loading application modules</p>
    </div>
  </div>
`;

Promise.all([
  import("./App.tsx"),
  import("./components/AppErrorBoundary"),
])
  .then(([appModule, boundaryModule]) => {
    const App = appModule.default;
    const AppErrorBoundary = boundaryModule.AppErrorBoundary;
    createRoot(rootElement).render(
      <AppErrorBoundary>
        <App />
      </AppErrorBoundary>
    );
  })
  .catch((error: unknown) => {
    const message = error instanceof Error ? error.message : String(error);
    console.error("Fatal bootstrap error:", error);
    rootElement.innerHTML = `
      <div style="min-height:100vh;display:flex;align-items:center;justify-content:center;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#f8fafc;color:#0f172a;">
        <div style="text-align:center;padding:24px;max-width:760px;">
          <h1 style="font-size:22px;font-weight:700;margin:0 0 10px 0;">VIGIL failed to start</h1>
          <p style="margin:0 0 14px 0;opacity:.85;">${message}</p>
          <p style="margin:0;opacity:.7;">Open DevTools console for full stack trace.</p>
        </div>
      </div>
    `;
  });
  