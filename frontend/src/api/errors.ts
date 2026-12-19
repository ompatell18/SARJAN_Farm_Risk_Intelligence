/** A failed API call, built from the Core API's problem+json document (code, detail, errors, requestId). */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly detail: string;
  readonly errors: string[];
  readonly requestId: string | null;

  constructor(status: number, code: string, detail: string, errors: string[] = [], requestId: string | null = null) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.detail = detail;
    this.errors = errors;
    this.requestId = requestId;
  }

  get isUnauthorized(): boolean { return this.status === 401; }
  get isForbidden(): boolean { return this.status === 403; }
  get isNotFound(): boolean { return this.status === 404; }
  get isConflict(): boolean { return this.status === 409; }
}

/** Plain-language messages for the codes officers are most likely to meet. */
const FRIENDLY: Record<string, string> = {
  UNAUTHENTICATED: 'Your session has ended. Please sign in again.',
  INVALID_TOKEN: 'Your session has ended. Please sign in again.',
  ACCESS_DENIED: 'Your role does not permit this action.',
  OFFICER_IDENTITY_MISMATCH: 'The officer identity did not match your signed-in account.',
  DECISION_ALREADY_RECORDED: 'A decision has already been recorded for this assessment or its loan application.',
  ASSESSMENT_NOT_DECIDABLE: 'This assessment cannot carry a decision (it failed or has no loan application).',
  OVERRIDE_REASON_REQUIRED: 'This decision goes against the risk estimate, so an override reason is required.',
  PARCEL_ALREADY_EXISTS: 'A parcel with this ID is already registered. Registered boundaries are never silently overwritten.',
  PARCEL_NOT_FOUND: 'No registered parcel has this ID. Register the parcel first.',
  APPLICATION_NOT_FOUND: 'The loan application was not found.',
  ASSESSMENT_NOT_FOUND: 'The assessment was not found.',
  ENGINE_UNAVAILABLE: 'The assessment engine is unavailable. No assessment was created; please retry later.',
  ENGINE_TIMEOUT: 'The assessment engine did not respond in time. No assessment was created; please retry.',
  ENGINE_ERROR: 'The assessment engine reported an internal error. No assessment was created.',
  ENGINE_INVALID_RESPONSE: 'The assessment engine returned an unusable response. No assessment was created.',
  ENGINE_REJECTED_REQUEST: 'The assessment engine rejected the request. No assessment was created.',
  MODEL_INFO_UNAVAILABLE: 'Model information is currently unavailable from the assessment engine.',
  NETWORK_ERROR: 'The Kshetrapal API could not be reached. Check your connection and that the service is running.',
  TIMEOUT: 'The request took too long and was cancelled. Please retry.',
};

export function friendlyMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return FRIENDLY[error.code] ?? error.detail ?? 'The request failed.';
  }
  return 'Something went wrong. Please retry.';
}
