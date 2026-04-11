import { http, HttpResponse } from 'msw';
import { API_TEXT_TO_SPEECH } from '../../constants';
import { mockPollySignedURL } from './responses';

export const restHandlers = [
  http.post(API_TEXT_TO_SPEECH, () => {
    return HttpResponse.json(mockPollySignedURL)
  }),
];