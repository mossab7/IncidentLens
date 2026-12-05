import { createServer, IncomingMessage, Server, ServerResponse } from "node:http";
import { AddressInfo } from "node:net";

export type CapturedEvent = { id: number; frame: string };

export class HeldEventStream {
  private readonly server: Server;
  private readonly ready: Promise<CapturedEvent>;
  private readonly cancelledSignal: Promise<void>;
  private readonly releaseSignal: Promise<void>;
  private resolveReady!: (event: CapturedEvent) => void;
  private rejectReady!: (error: Error) => void;
  private resolveCancelled!: () => void;
  private resolveRelease!: () => void;
  private releaseGate!: () => void;
  private cancelled = false;
  private released = false;
  private closed = false;
  private activeController: AbortController | null = null;
  private activeResponse: ServerResponse | null = null;
  url = "";
  authorization: string | undefined;

  private constructor(readonly investigationId: string) {
    this.ready = new Promise((resolve, reject) => { this.resolveReady = resolve; this.rejectReady = reject; });
    this.cancelledSignal = new Promise((resolve) => { this.resolveCancelled = resolve; });
    this.releaseSignal = new Promise((resolve) => { this.resolveRelease = resolve; });
    const gate = new Promise<void>((resolve) => { this.releaseGate = resolve; });
    this.server = createServer((request, response) => {
      if (request.method === "OPTIONS") {
        response.writeHead(204, {
          "Access-Control-Allow-Origin": "*",
          "Access-Control-Allow-Headers": "Authorization, Last-Event-ID",
          "Access-Control-Allow-Methods": "GET, OPTIONS",
        });
        response.end();
        return;
      }
      void this.proxy(request, response, gate);
    });
  }

  static async create(investigationId: string): Promise<HeldEventStream> {
    const proxy = new HeldEventStream(investigationId);
    await new Promise<void>((resolve, reject) => {
      proxy.server.once("error", reject);
      proxy.server.listen(0, "0.0.0.0", resolve);
    });
    const address = proxy.server.address() as AddressInfo;
    proxy.url = `http://127.0.0.1:${address.port}/events`;
    return proxy;
  }

  async waitForEvent(): Promise<CapturedEvent> {
    return Promise.race([
      this.ready,
      new Promise<never>((_, reject) => setTimeout(() => reject(new Error("Timed out waiting for real backend SSE event")), 10_000)),
    ]);
  }

  async waitForCancellation(): Promise<void> {
    return Promise.race([
      this.cancelledSignal,
      new Promise<never>((_, reject) => setTimeout(() => reject(new Error("UI did not cancel the old SSE response")), 5_000)),
    ]);
  }

  release() {
    if (!this.released) {
      this.released = true;
      this.releaseGate();
    }
  }

  async waitForRelease(): Promise<void> {
    return this.releaseSignal;
  }

  async close(): Promise<void> {
    this.release();
    if (this.closed) return;
    this.closed = true;
    this.activeController?.abort();
    this.activeResponse?.destroy();
    await new Promise<void>((resolve) => this.server.close(() => resolve()));
  }

  private async proxy(request: IncomingMessage, response: ServerResponse, gate: Promise<void>): Promise<void> {
    const controller = new AbortController();
    this.activeController = controller;
    this.activeResponse = response;
    response.on("close", () => {
      if (!response.writableEnded) {
        this.cancelled = true;
        controller.abort();
        this.resolveCancelled();
      }
    });
    try {
      const authorization = request.headers.authorization;
      const cursor = request.headers["last-event-id"];
      this.authorization = Array.isArray(authorization) ? authorization[0] : authorization;
      const upstream = await fetch(`http://api:8000/api/v1/investigations/${this.investigationId}/events`, {
        headers: {
          Authorization: this.authorization ?? "",
          "Last-Event-ID": Array.isArray(cursor) ? cursor[0] ?? "0" : cursor ?? "0",
        },
        signal: controller.signal,
      });
      response.writeHead(upstream.status, {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Headers": "Authorization, Last-Event-ID",
        "Access-Control-Allow-Methods": "GET, OPTIONS",
        "Cache-Control": "no-cache",
        "Content-Type": "text/event-stream",
      });
      response.flushHeaders();
      if (!upstream.ok || !upstream.body) throw new Error(`Real SSE upstream failed (${upstream.status})`);
      const reader = upstream.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) throw new Error("Real SSE upstream ended before an event");
        buffer += decoder.decode(chunk.value, { stream: true }).replaceAll("\r\n", "\n");
        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";
        const frame = frames.find((candidate) => /^id: \d+$/m.test(candidate) && /^event: /m.test(candidate));
        if (!frame) continue;
        const id = Number(frame.match(/^id: (\d+)$/m)?.[1]);
        this.resolveReady({ id, frame: `${frame}\n\n` });
        await gate;
        if (!response.destroyed && !this.cancelled) {
          response.write(`${frame}\n\n`);
          response.end();
        }
        this.resolveRelease();
        await reader.cancel().catch(() => undefined);
        return;
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        this.rejectReady(error as Error);
        if (!response.destroyed) response.destroy(error as Error);
      }
    }
  }
}
