import { BrowserRouter } from 'react-router-dom';
import { AuthProvider } from '@/context/AuthContext';
import AppRouter from '@/router/AppRouter';
import { ConfirmProvider } from '@/context/ConfirmContext';
import { DayProvider } from '@/context/DayContext';
import { TaskModalProvider, TaskModalsHost } from '@/context/TaskModalContext';
import { EventModalProvider, EventModalsHost } from '@/context/EventModalContext';
import { RoutineModalProvider } from '@/context/RoutineModalContext';
import { ShoppingModalProvider } from '@/context/ShoppingModalContext';
import { ArchiveHeaderProvider } from '@/context/ArchiveHeaderContext';
import { TrackerModalStackProvider } from '@/context/TrackerModalStackContext';
import { TrackerModalStackHost } from '@/components/trackers/shared/TrackerModalStackHost';
import { TailscaleGate } from '@/components/TailscaleGate';
import AppErrorBoundary from '@/components/AppErrorBoundary';
import AppUpdateChecker from '@/components/AppUpdateChecker';
import { SystemBroadcastModal } from '@/components/shared/notifications/SystemBroadcastModal';
import { CrossDeviceResumeSyncHost } from '@/hooks/useCrossDeviceResumeSync';

function App() {
  return (
    <BrowserRouter>
      <AppErrorBoundary>
        <TailscaleGate>
          <AppUpdateChecker />
          <ConfirmProvider>
            <AuthProvider>
              <DayProvider>
                <CrossDeviceResumeSyncHost />
                <EventModalProvider>
                  <TaskModalProvider>
                    <RoutineModalProvider>
                      <ShoppingModalProvider>
                        <ArchiveHeaderProvider>
                          <TrackerModalStackProvider>
                            <SystemBroadcastModal />
                            <TrackerModalStackHost />
                            <EventModalsHost />
                            <TaskModalsHost />
                            <AppRouter />
                          </TrackerModalStackProvider>
                        </ArchiveHeaderProvider>
                      </ShoppingModalProvider>
                    </RoutineModalProvider>
                  </TaskModalProvider>
                </EventModalProvider>
              </DayProvider>
            </AuthProvider>
          </ConfirmProvider>
        </TailscaleGate>
      </AppErrorBoundary>
    </BrowserRouter>
  );
}

export default App;