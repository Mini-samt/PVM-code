import { DurableObject } from "cloudflare:workers";

interface Env {
  PVM_CONTAINER: DurableObjectNamespace<PvmContainer>;
}

const PORT = 8080;
const INACTIVITY_TIMEOUT_MS = 30 * 60 * 1000;

export class PvmContainer extends DurableObject<Env> {
  private starting: Promise<void> | undefined;

  async fetch(request: Request): Promise<Response> {
    this.starting ??= this.startAndWaitForPort().finally(() => {
      this.starting = undefined;
    });
    await this.starting;

    const url = new URL(request.url);
    url.protocol = "http:";
    url.host = "container";
    const forwarded = new Request(url, request);
    forwarded.headers.delete("host");

    const container = this.ctx.container;
    if (!container) {
      throw new Error("PVM container is unavailable.");
    }
    return container.getTcpPort(PORT).fetch(forwarded);
  }

  private async startAndWaitForPort(): Promise<void> {
    const container = this.ctx.container;
    if (!container) {
      throw new Error("PVM container is unavailable.");
    }

    await container.setInactivityTimeout(INACTIVITY_TIMEOUT_MS);
    if (!container.running) {
      container.start({
        image: container.images.base,
        instance: "standard-1",
        enableInternet: false,
      });
    }

    const port = container.getTcpPort(PORT);
    let lastError: unknown;
    for (let attempt = 0; attempt < 100; attempt++) {
      try {
        const response = await port.fetch("http://container/health", {
          signal: AbortSignal.timeout(1000),
        });
        await response.body?.cancel();
        if (response.ok) {
          return;
        }
        lastError = new Error(
          `Container health check returned ${response.status}.`,
        );
      } catch (error) {
        lastError = error;
      }
      await scheduler.wait(200);
    }

    throw new Error(
      `PVM container did not become ready: ${String(lastError)}`,
    );
  }
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    return env.PVM_CONTAINER.getByName("pvm-web").fetch(request);
  },
};
