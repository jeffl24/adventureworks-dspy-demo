// Local-only: the API accepts requests without an Authorization header
// when JWT_AUTH_MODE=local (see api/src/utilities/jwt.py). Returning an
// empty object keeps the call sites simple — fetch() is happy with {}
// and the backend injects a mock local_user.
export const getAuthorizedHeaders = async (): Promise<Record<string, string>> => {
  return {};
};
