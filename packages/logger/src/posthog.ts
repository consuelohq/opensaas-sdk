import { PostHog } from 'posthog-node';
import type { Transport, LogEntry } from './index.js';

export interface PostHogTransportConfig {
  apiKey: string;
  host?: string;
}

export class PostHogTransport implements Transport {
  private client: PostHog;

  constructor(config: PostHogTransportConfig) {
    this.client = new PostHog(config.apiKey, {
      host: config.host ?? 'https://us.i.posthog.com',
      flushAt: 20,
      flushInterval: 10000,
    });
  }

  send(entry: LogEntry): void {
    const distinctId = (entry.attributes?.userId as string) ?? 'system';

    this.client.capture({
      distinctId,
      event: `log:${entry.level}`,
      properties: {
        message: entry.message,
        component: entry.component,
        timestamp: entry.timestamp,
        level: entry.level,
        ...entry.attributes,
      },
    });
  }

  async shutdown(): Promise<void> {
    await this.client.shutdown();
  }
}
