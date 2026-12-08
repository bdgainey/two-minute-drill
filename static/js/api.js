/* Same-origin transport. The controller retains mutation IDs across retries. */
(function () {
  'use strict';

  class ApiError extends Error {
    constructor(message, status, code) {
      super(message);
      this.status = status;
      this.code = code;
    }
  }

  async function request(path, data) {
    const options = { cache: 'no-store', signal: AbortSignal.timeout(8000) };
    if (data !== undefined) {
      options.method = 'POST';
      options.headers = { 'Content-Type': 'application/json' };
      options.body = JSON.stringify(data);
    }
    try {
      const response = await fetch('/api/' + path, options);
      const result = await response.json();
      if (!response.ok) {
        throw new ApiError(result.error?.message || 'The game is temporarily unavailable.',
          response.status, result.error?.code);
      }
      return result;
    } catch (error) {
      if (error instanceof ApiError) throw error;
      throw new ApiError('Connection interrupted. You can retry.', 0, 'network');
    }
  }

  window.api = request;
})();
