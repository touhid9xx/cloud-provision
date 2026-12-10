import { ApiError } from "@/lib/api";

/** One human sentence for any failure a page can hit (API envelope or network). */
export function describeApiError(error: unknown): string {
  if (error instanceof ApiError) {
    const problems = error.details?.problems;
    if (Array.isArray(problems) && problems.length > 0) {
      return `${error.message} (${problems.map(String).join(", ")})`;
    }
    return error.message;
  }
  return "Could not reach the API. Is the backend running on 127.0.0.1:8000?";
}
