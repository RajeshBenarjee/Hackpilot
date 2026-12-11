import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";
import { dispatch, resetApi } from "./api";

// openapi-fetch keeps the fetch it was created with, so the stub must be in place before
// any module imports the client; it forwards to whatever routes the test registered.
globalThis.fetch = dispatch as typeof fetch;

afterEach(() => {
  cleanup();
  resetApi();
});
