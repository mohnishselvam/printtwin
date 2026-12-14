import { useEffect, useState } from 'react';

export function useTwinStream() {
  const [state, setState] = useState(null);
  const [history, setHistory] = useState([]);
  const [connection, setConnection] = useState('Connecting');

  useEffect(() => {
    const stream = new EventSource('/api/stream');
    let timeout;
    let session;
    function watch() {
      clearTimeout(timeout);
      timeout = setTimeout(() => setConnection('Delayed'), 4500);
    }
    watch();
    stream.onerror = () => {
      clearTimeout(timeout);
      setConnection('Reconnecting');
    };
    stream.onmessage = event => {
      watch();
      try {
        const data = JSON.parse(event.data);
        if (!data.telemetry) {
          setConnection('Monitoring interrupted');
          return;
        }
        setConnection('Connected');
        setState(data);
        const reset = session !== data.session_id;
        session = data.session_id;
        const point = { ...data.telemetry, time: data.sample_time };
        setHistory(previous => {
          if (reset) return [point];
          if (previous.at(-1)?.time === point.time) return previous;
          return [...previous.slice(-59), point];
        });
      } catch {
        setConnection('Invalid update');
      }
    };
    return () => {
      stream.close();
      clearTimeout(timeout);
    };
  }, []);
  return { state, history, connection };
}
