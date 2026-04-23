import { useEffect, useRef } from 'react';

import { useVigilRealtime } from '../providers/VigilRealtimeProvider';

export type { Incident } from '../providers/VigilRealtimeProvider';

export function useRealtimeIncidents(
  onIncidentReceived?: (id: string) => void,
  _offlineMode: boolean = false,
  _currentUserName?: string
) {
  const realtime = useVigilRealtime();
  const lastHandledIncidentIdRef = useRef<string | null>(null);

  useEffect(() => {
    if (!onIncidentReceived || !realtime.lastIncomingIncidentId) return;
    if (lastHandledIncidentIdRef.current === realtime.lastIncomingIncidentId) return;
    lastHandledIncidentIdRef.current = realtime.lastIncomingIncidentId;
    onIncidentReceived(realtime.lastIncomingIncidentId);
  }, [onIncidentReceived, realtime.lastIncomingIncidentId]);

  return {
    incidents: realtime.incidents,
    activeIncidents: realtime.activeIncidents,
    resolveIncident: realtime.resolveIncident,
    dismissIncident: realtime.dismissIncident,
    acknowledgeIncident: realtime.acknowledgeIncident,
    dispatchIncident: realtime.dispatchIncident,
    commentIncident: realtime.commentIncident,
    soundEnabled: realtime.soundEnabled,
    toggleSound: realtime.toggleSound,
    dismissAllIncidents: realtime.dismissAllIncidents,
    confirmIncident: realtime.confirmIncident,
    rejectIncident: realtime.rejectIncident,
  };
}
