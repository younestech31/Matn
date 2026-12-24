import { AppProviders, type AppProvidersProps } from './AppProviders';
import { AppShell } from './AppShell';

export interface AppProps extends Omit<AppProvidersProps, 'children'> {}

export function App(props: AppProps) {
  return (
    <AppProviders {...props}>
      <AppShell />
    </AppProviders>
  );
}
