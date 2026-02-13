import { execSync } from 'node:child_process';
import * as fs from 'node:fs';
import * as path from 'node:path';
import * as https from 'node:https';
import ora from 'ora';
import { createLogger } from '@consuelo/logger';

const logger = createLogger('CLI:Whisper');

const MODELS = {
  tiny: {
    url: 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.bin',
    size: '75 MB',
    bytes: 78_000_000,
  },
  base: {
    url: 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin',
    size: '150 MB',
    bytes: 148_000_000,
  },
} as const;

const MODELS_DIR = path.join(process.env.HOME ?? '', '.opensaas', 'models');

export type WhisperModelSize = keyof typeof MODELS;

export async function setupWhisper(modelSize: WhisperModelSize): Promise<string> {
  const model = MODELS[modelSize];
  const modelPath = path.join(MODELS_DIR, `whisper-${modelSize}.bin`);

  fs.mkdirSync(MODELS_DIR, { recursive: true });

  const spinner = ora(`Downloading whisper ${modelSize} model...`).start();
  try {
    await downloadWithProgress(model.url, modelPath, model.bytes, (progress) => {
      spinner.text = `Downloading whisper ${modelSize} model... ${progress}%`;
    });
    spinner.succeed('Model downloaded');
  } catch (err: unknown) {
    spinner.fail('Download failed');
    try { fs.unlinkSync(modelPath); } catch { /* cleanup best-effort */ }
    throw err;
  }

  spinner.start('Installing pywhispercpp...');
  try {
    execSync('pip install pywhispercpp', { stdio: 'ignore' });
    spinner.succeed('pywhispercpp installed');
  } catch {
    spinner.warn('pywhispercpp install skipped (pip not available)');
  }

  spinner.start('Verifying model...');
  const stats = fs.statSync(modelPath);
  if (stats.size < model.bytes * 0.9) {
    spinner.fail('Model file appears corrupted');
    throw new Error('Model file appears corrupted');
  }
  spinner.succeed('Model verified');

  logger.info(`\n✓ Local speech-to-text ready!\n  Model location: ${modelPath}\n`);
  return modelPath;
}

function downloadWithProgress(
  url: string,
  dest: string,
  totalBytes: number,
  onProgress: (percent: number) => void
): Promise<void> {
  return new Promise((resolve, reject) => {
    const file = fs.createWriteStream(dest);
    let downloaded = 0;

    file.on('error', (err) => {
      reject(new Error(`Failed to write model file: ${err.message}`, { cause: err }));
    });

    const request = (targetUrl: string): void => {
      https.get(targetUrl, (response) => {
        if (response.statusCode === 302 || response.statusCode === 301) {
          const redirectUrl = response.headers.location;
          if (redirectUrl) {
            request(redirectUrl);
            return;
          }
        }

        response.on('data', (chunk: Buffer) => {
          downloaded += chunk.length;
          const percent = Math.round((downloaded / totalBytes) * 100);
          onProgress(Math.min(percent, 100));
        });

        response.pipe(file);
        file.on('finish', () => {
          file.close();
          resolve();
        });
      }).on('error', (err) => {
        file.close();
        reject(new Error(`Whisper model download error: ${err.message}`, { cause: err }));
      });
    };

    request(url);
  });
}
