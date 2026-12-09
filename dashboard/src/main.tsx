import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { queryClient } from "./api/client";
import "./style.css";
async function bootstrap() {
  if (import.meta.env.DEV) {
    try {
      const { startMocks } = await import("./mocks/browser");
      await startMocks();
    } catch (error) {
      console.warn("Preview data unavailable", error);
    }
  }
  ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </QueryClientProvider>
    </React.StrictMode>,
  );
}
void bootstrap();
