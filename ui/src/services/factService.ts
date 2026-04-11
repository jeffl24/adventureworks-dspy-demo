import { fetchData, deleteData } from './apiService';
import { AtomicFact, FactLearningQueueItem, FactFormData, QueueReviewData } from '../types/factTypes';
import { getAuthorizedHeaders } from '../utils/authUtils';
import { API_HOST } from '../constants';

// Fact management endpoints
export const getFacts = async (): Promise<AtomicFact[]> => {
  return fetchData<AtomicFact[]>(`${API_HOST}/private/facts/`, {
    headers: await getAuthorizedHeaders(),
  });
};

export const createFact = async (factData: FactFormData): Promise<AtomicFact> => {
  return fetchData<AtomicFact>(`${API_HOST}/private/facts/`, {
    method: 'POST',
    headers: await getAuthorizedHeaders(),
    body: factData,
  });
};

export const updateFact = async (id: number, factData: FactFormData): Promise<AtomicFact> => {
  return fetchData<AtomicFact>(`${API_HOST}/private/facts/${id}`, {
    method: 'PUT',
    headers: await getAuthorizedHeaders(),
    body: factData,
  });
};

export const deleteFact = async (id: number): Promise<void> => {
  return deleteData(`${API_HOST}/private/facts/${id}`, {
    headers: await getAuthorizedHeaders(),
  });
};

// Learning queue endpoints
export const getQueueItems = async (): Promise<FactLearningQueueItem[]> => {
  return fetchData<FactLearningQueueItem[]>(`${API_HOST}/private/facts/queue/`, {
    headers: await getAuthorizedHeaders(),
  });
};

export const reviewQueueItem = async (id: number, reviewData: QueueReviewData): Promise<FactLearningQueueItem> => {
  return fetchData<FactLearningQueueItem>(`${API_HOST}/private/facts/queue/${id}/review`, {
    method: 'POST',
    headers: await getAuthorizedHeaders(),
    body: reviewData,
  });
};

export const deleteQueueItem = async (id: number): Promise<void> => {
  return deleteData(`${API_HOST}/private/facts/queue/${id}`, {
    headers: await getAuthorizedHeaders(),
  });
};
