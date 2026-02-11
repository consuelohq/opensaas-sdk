import { Dialer } from '@consuelo/dialer';
import type { ApiRequest, ApiResponse } from '../types.js';
import type { RouteDefinition } from './index.js';

interface CallBody {
  to: string;
  from?: string;
  userId?: string;
  statusCallbackUrl?: string;
}

/** /v1/calls routes wired to @consuelo/dialer */
export function callRoutes(): RouteDefinition[] {
  return [
    {
      method: 'POST',
      path: '/v1/calls',
      handler: async (req, res) => {
        const body = req.body as CallBody | undefined;
        if (!body?.to) {
          res.status(400).json({ error: { code: 'INVALID_REQUEST', message: 'Missing "to" field' } });
          return;
        }

        const dialer = new Dialer({
          credentials: {
            accountSid: process.env.TWILIO_ACCOUNT_SID ?? '',
            authToken: process.env.TWILIO_AUTH_TOKEN ?? '',
          },
        });

        const result = await dialer.dial({
          to: body.to,
          from: body.from ?? '',
          userId: body.userId ?? req.apiKeyContext?.userId ?? '',
          statusCallbackUrl: body.statusCallbackUrl,
        });

        if (!result.success) {
          res.status(500).json({ error: { code: 'DIAL_FAILED', message: result.error ?? 'Unknown error' } });
          return;
        }

        res.status(201).json({ callSid: result.callSid, status: 'initiated' });
      },
    },
    {
      method: 'GET',
      path: '/v1/calls/:id',
      handler: async (req, res) => {
        // Status lookup would require Twilio API call — return placeholder for now
        res.status(200).json({ callSid: req.params?.id, status: 'in-progress' });
      },
    },
    {
      method: 'POST',
      path: '/v1/calls/:id/hangup',
      handler: async (req, res) => {
        const callSid = req.params?.id;
        if (!callSid) {
          res.status(400).json({ error: { code: 'INVALID_REQUEST', message: 'Missing call ID' } });
          return;
        }

        const dialer = new Dialer({
          credentials: {
            accountSid: process.env.TWILIO_ACCOUNT_SID ?? '',
            authToken: process.env.TWILIO_AUTH_TOKEN ?? '',
          },
        });

        const result = await dialer.hangup(callSid);
        if (!result.success) {
          res.status(500).json({ error: { code: 'HANGUP_FAILED', message: result.error ?? 'Unknown error' } });
          return;
        }

        res.status(200).json({ callSid, status: 'completed' });
      },
    },
  ];
}
