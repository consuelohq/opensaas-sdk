import type { ApiRequest, ApiResponse } from '../types.js';

/** Route descriptor — framework-agnostic */
export interface RouteDefinition {
  method: 'GET' | 'POST' | 'PUT' | 'DELETE';
  path: string;
  handler: (req: ApiRequest, res: ApiResponse) => Promise<void>;
}

// Re-export route modules
export { callRoutes } from './calls.js';
export { coachingRoutes } from './coaching.js';
export { contactRoutes } from './contacts.js';

/** /v1/analytics routes */
export function analyticsRoutes(): RouteDefinition[] {
  return [
    { method: 'POST', path: '/v1/analytics/analyze', handler: async (req, res) => {
      res.status(200).json({ message: 'Use @consuelo/analytics for full implementation' });
    }},
    { method: 'GET', path: '/v1/analytics/transcript/:callSid', handler: async (req, res) => {
      res.status(200).json({ callSid: req.params?.callSid, transcript: [] });
    }},
    { method: 'GET', path: '/v1/analytics/metrics', handler: async (_req, res) => {
      res.status(200).json({ metrics: {} });
    }},
  ];
}

/** /v1/webhooks routes (Twilio callbacks) */
export function webhookRoutes(): RouteDefinition[] {
  return [
    { method: 'POST', path: '/v1/webhooks/transcription', handler: async (_req, res) => {
      res.status(200).json({ received: true });
    }},
    { method: 'POST', path: '/v1/webhooks/status', handler: async (_req, res) => {
      res.status(200).json({ received: true });
    }},
  ];
}

/** All v1 routes combined */
export function allRoutes(): RouteDefinition[] {
  // Import dynamically to avoid circular deps
  const { callRoutes: calls } = require('./calls.js');
  const { coachingRoutes: coaching } = require('./coaching.js');
  const { contactRoutes: contacts } = require('./contacts.js');

  return [
    ...calls(),
    ...coaching(),
    ...contacts(),
    ...analyticsRoutes(),
    ...webhookRoutes(),
  ];
}
