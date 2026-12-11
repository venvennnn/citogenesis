import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { ApiError } from "./api";
import { Landing } from "./pages/Landing";
import { SuitePage } from "./pages/SuitePage";
import { TracePage } from "./pages/TracePage";

const client = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: (failureCount, error) => {
        if (error instanceof ApiError && (error.status === 404 || error.status === 400)) {
          return false;
        }
        return failureCount < 1;
      },
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/traces/:id" element={<TracePage />} />
          <Route path="/suite" element={<SuitePage />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
