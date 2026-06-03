import { useEffect, useMemo, useState } from 'react';
import { AlertCircle, Play, Video } from 'lucide-react';

import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Button } from './ui/button';
import { useI18n } from '../i18n/I18nProvider';
import { WebcamLiveDetectModal } from './WebcamLiveDetectModal';

interface LiveDemoPanelProps {
  autoOpen?: boolean;
}

function isSecureContext(): boolean {
  if (typeof window === 'undefined') return false;
  if (window.isSecureContext) return true;
  const host = window.location.hostname;
  return host === 'localhost' || host === '127.0.0.1' || host === '::1';
}

export function LiveDemoPanel({ autoOpen = true }: LiveDemoPanelProps) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const secure = useMemo(() => isSecureContext(), []);

  useEffect(() => {
    if (autoOpen) setOpen(true);
  }, [autoOpen]);

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <div className="rounded-lg border border-blue-500/30 bg-blue-500/20 p-2">
          <Video className="h-6 w-6 text-blue-400" />
        </div>
        <div>
          <h2 className="text-2xl font-bold">{t('demo.title')}</h2>
          <p className="text-sm text-muted-foreground">{t('demo.webcamSubtitle')}</p>
        </div>
      </div>

      {!secure && (
        <div className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 text-sm text-amber-700 dark:text-amber-300">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" />
          <div>
            <div className="font-semibold">Camera access requires a secure context.</div>
            <div className="mt-1 text-amber-700/90 dark:text-amber-300/90">
              Browsers block <code>getUserMedia</code> on plain HTTP from a LAN IP. Open this page over <code>https://</code>
              {' '}or via <code>http://localhost:3000</code>. Current origin: <code>{typeof window !== 'undefined' ? window.location.origin : ''}</code>.
            </div>
          </div>
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle>{t('demo.startLive')}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-muted-foreground">{t('demo.webcamTip')}</p>
          <Button
            onClick={() => setOpen(true)}
            disabled={!secure}
            className="bg-blue-600 hover:bg-blue-700"
          >
            <Play className="mr-2 h-4 w-4" />
            {t('demo.openWebcam')}
          </Button>
        </CardContent>
      </Card>

      <WebcamLiveDetectModal isOpen={open} onClose={() => setOpen(false)} />
    </div>
  );
}
