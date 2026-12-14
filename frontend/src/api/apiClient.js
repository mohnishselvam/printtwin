const API_BASE = '/api';

async function request(path, options) {
  const response = await fetch(`${API_BASE}${path}`, options);
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.error || `Request failed (${response.status})`);
  }

  return data;
}

export const apiClient = {

  async startSimulation() {
    return request('/simulate/start', { method: 'POST' });
  },

  async pauseSimulation() {
    return request('/simulate/pause', { method: 'POST' });
  },

  async resetSimulation() {
    return request('/simulate/reset', { method: 'POST' });
  },

  async setFault(faultType) {
    return request('/simulate/fault', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: faultType })
    });
  },

  async setSensorDefect(defectId) {
    return request('/simulate/sensor_defect', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ defect_id: defectId })
    });
  },

  async getSensorsCatalog() {
    return request('/sensors/catalog');
  }
};
