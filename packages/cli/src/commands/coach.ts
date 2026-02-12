import * as fs from 'node:fs';
import { Coach } from '@consuelo/coaching';
import type { Message } from '@consuelo/coaching';
import { loadConfig } from '../config.js';
import { log, error, json, isJson } from '../output.js';
import { captureError } from '../sentry.js';

function parseTranscript(content: string): Message[] {
  const messages: Message[] = [];
  for (const line of content.split('\n')) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    const match = trimmed.match(/^(agent|rep|sales_rep|customer|client|prospect)\s*:\s*(.+)/i);
    if (match) {
      const role = /^(agent|rep|sales_rep)$/i.test(match[1]) ? 'sales_rep' : 'customer';
      messages.push({ role, content: match[2].trim() });
    } else if (messages.length) {
      messages[messages.length - 1].content += ' ' + trimmed;
    }
  }
  return messages;
}

export async function coachCommand(opts: { transcript?: string }): Promise<void> {
  if (!opts.transcript) {
    error('provide a transcript file: consuelo coach --transcript <file>');
    process.exit(1);
  }
  if (!fs.existsSync(opts.transcript)) {
    error(`file not found: ${opts.transcript}`);
    process.exit(1);
  }

  const config = loadConfig();
  if (!config.llmApiKey) {
    error('not configured — run `consuelo init` to set your LLM API key');
    process.exit(1);
  }

  const content = fs.readFileSync(opts.transcript, 'utf-8');
  const messages = parseTranscript(content);
  if (!messages.length) {
    error('no conversation found — expected lines like "Agent: ..." and "Customer: ..."');
    process.exit(1);
  }

  log(`analyzing ${messages.length} messages...`);

  const coach = new Coach({
    provider: config.llmProvider ?? 'groq',
    apiKey: config.llmApiKey,
  });

  try {
    const result = await coach.analyzeCall(messages);

    if (isJson()) {
      json(result);
      return;
    }

    log('');
    log(`score: ${result.overall_score}/100`);
    log('');
    if (result.strengths.length) {
      log('strengths:');
      result.strengths.forEach((s) => log(`  ✓ ${s}`));
      log('');
    }
    if (result.improvement_areas.length) {
      log('areas to improve:');
      result.improvement_areas.forEach((a) => log(`  → ${a}`));
      log('');
    }
    if (result.action_items.length) {
      log('action items:');
      result.action_items.forEach((a) => log(`  • ${a}`));
      log('');
    }
    if (result.sentiment_analysis) {
      const s = result.sentiment_analysis;
      log(`sentiment: ${s.customer_sentiment} | engagement: ${s.engagement_level}`);
    }
    if (result.performance_metrics) {
      const m = result.performance_metrics;
      log(`talk ratio: ${Math.round(m.talk_ratio * 100)}% | questions: ${m.questions_asked} | objections handled: ${m.objections_handled}`);
    }
  // HACK: err typed as any for status code access on heterogeneous error shapes
  } catch (err: any) {
    captureError(err, { command: 'coach' });
    if (err?.status === 401) {
      error('invalid API key — run `consuelo init` to update');
    } else if (err?.status === 429) {
      error('rate limited — try again in a moment');
    } else {
      error(err?.message ?? 'analysis failed');
    }
    process.exit(1);
  }
}
