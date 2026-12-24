/**
 * Structured error wrapper for failures returned by QWebChannel or HTTP Bridge.
 */
export interface BridgeErrorDetails {
  error?: string;
  code?: string;
  kind?: string;
  api_version?: string;
}

export class BridgeError extends Error {
  readonly code?: string;
  readonly kind?: string;
  readonly apiVersion?: string;

  constructor(message: string, details?: BridgeErrorDetails) {
    super(message);
    this.name = 'BridgeError';
    this.code = details?.code;
    this.kind = details?.kind;
    this.apiVersion = details?.api_version;
  }
}

export function createBridgeError(
  data: BridgeErrorDetails | null | undefined,
  fallbackMessage: string,
): BridgeError {
  const message = data && typeof data.error === 'string' && data.error.trim()
    ? data.error
    : fallbackMessage;
  return new BridgeError(message, data ?? undefined);
}

export function getErrorMessage(error: unknown, fallback = 'تعذّر تنفيذ العملية'): string {
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return fallback;
}
