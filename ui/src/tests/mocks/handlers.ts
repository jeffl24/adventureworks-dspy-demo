import { http, HttpResponse } from 'msw';
import { API_SIGNED_SOURCE, API_TEXT_TO_SPEECH } from '../../constants';
import { mockPollySignedURL, mockSignedSourceUrl } from './responses';

export const restHandlers = [
  http.get(`${API_SIGNED_SOURCE}/*`, () => {
    return HttpResponse.json(mockSignedSourceUrl);
  }),
  http.post(API_TEXT_TO_SPEECH, () => {
    return HttpResponse.json(mockPollySignedURL)
  }),
];