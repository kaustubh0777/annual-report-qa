import { defineConfig, devices } from "@playwright/test";

const live = process.env.BASE_URL;

export default defineConfig({
  testDir: "e2e",
  testMatch: live ? "live.spec.ts" : "app.spec.ts",
  timeout: live ? 60_000 : 15_000,
  fullyParallel: true,
  reporter: "list",
  use: { baseURL: live ?? "http://localhost:3100" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "phone", use: { ...devices["Pixel 7"] } },
  ],
  webServer: live
    ? undefined
    : { command: "npm run start -- --port 3100", url: "http://localhost:3100", timeout: 30_000 },
});
