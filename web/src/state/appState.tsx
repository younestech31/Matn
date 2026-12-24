import {
  createContext,
  useContext,
  useReducer,
  type Dispatch,
  type ReactNode,
} from 'react';

export type ScreenKey = 'dashboard' | 'reception' | 'editor' | 'models' | 'settings';

export interface ReceptionFilterState {
  query: string;
  state: string;
  onlyMissing: boolean;
}

export interface AppUiState {
  activeScreen: ScreenKey;
  selectedDepotId: number | null;
  notice: string | null;
  receptionFilter: ReceptionFilterState;
}

export type AppUiAction =
  | { type: 'navigate'; screen: ScreenKey; depotId?: number | null }
  | { type: 'notify'; message: string | null }
  | { type: 'setReceptionFilter'; filter: ReceptionFilterState };

const initialState: AppUiState = {
  activeScreen: 'dashboard',
  selectedDepotId: null,
  notice: null,
  receptionFilter: {
    query: '',
    state: '',
    onlyMissing: false,
  },
};

function appUiReducer(state: AppUiState, action: AppUiAction): AppUiState {
  switch (action.type) {
    case 'navigate':
      return {
        ...state,
        activeScreen: action.screen,
        selectedDepotId: action.depotId !== undefined ? action.depotId : state.selectedDepotId,
      };
    case 'notify':
      return { ...state, notice: action.message };
    case 'setReceptionFilter':
      return { ...state, receptionFilter: action.filter };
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
