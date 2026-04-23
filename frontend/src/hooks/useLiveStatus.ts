import { useVigilRealtime, type LiveCamera } from '../providers/VigilRealtimeProvider';

export interface CameraStatus extends LiveCamera {}

export interface LiveStatusResponse {
  cameras: CameraStatus[];
  systemStatus: string;
  timestamp: string;
}

export function useLiveStatus() {
  return useVigilRealtime();
}
