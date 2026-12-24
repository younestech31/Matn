import {
  createContext,
  useContext,
  useReducer,
  type Dispatch,
  type ReactNode,
} from 'react';

export type ScreenKey = 'dashboard' | 'reception' | 'editor' | 'models' | 'settings';

export interface AppUiState {
  activeScreen: ScreenKey;
  notice: string | null;
}

export type AppUiAction =
  | { type: 'navigate'; screen: ScreenKey }
  | { type: 'notify'; message: string | null };

const initialState: AppUiState = {
  activeScreen: 'dashboard',
  notice: null,
};

function appUiReducer(state: AppUiState, action: AppUiAction): AppUiState {
  switch (action.type) {
    case 'navigate':
      return { ...state, activeScreen: action.screen };
    case 'notify':
      return { ...state, notice: action.message };
  }
}

interface AppStateContextValue {
  state: AppUiState;
  dispatch: Dispatch<AppUiAction>;
}

const AppStateContext = createContext<AppStateContextValue | null>(null);

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(appUiReducer, initialState);
  return (
    <AppStateContext.Provider value={{ state, dispatch }}>
      {children}
    </AppStateContext.Provider>
  );
}

export function useAppState(): AppStateContextValue {
  const ctx = useContext(AppStateContext);
  if (!ctx) {
    throw new Error('useAppState must be used inside AppStateProvider');
  }
  return ctx;
}
