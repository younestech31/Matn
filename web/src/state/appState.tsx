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

export interface ModelsFilterState {
  query: string;
  typeLabel: string;
}

export interface AppUiState {
  activeScreen: ScreenKey;
  selectedDepotId: number | null;
  settingsAnchor: 'library' | null;
  notice: string | null;
  receptionFilter: ReceptionFilterState;
  modelsFilter: ModelsFilterState;
}

export type AppUiAction =
  | {
      type: 'navigate';
      screen: ScreenKey;
      depotId?: number | null;
      settingsAnchor?: 'library' | null;
    }
  | { type: 'notify'; message: string | null }
  | { type: 'setReceptionFilter'; filter: ReceptionFilterState }
  | { type: 'setModelsFilter'; filter: ModelsFilterState };

const initialState: AppUiState = {
  activeScreen: 'dashboard',
  selectedDepotId: null,
  settingsAnchor: null,
  notice: null,
  receptionFilter: {
    query: '',
    state: '',
    onlyMissing: false,
  },
  modelsFilter: {
    query: '',
    typeLabel: '',
  },
};

function appUiReducer(state: AppUiState, action: AppUiAction): AppUiState {
  switch (action.type) {
    case 'navigate':
      return {
        ...state,
        activeScreen: action.screen,
        selectedDepotId: action.depotId !== undefined ? action.depotId : state.selectedDepotId,
        settingsAnchor:
          action.screen === 'settings' ? (action.settingsAnchor ?? null) : null,
      };
    case 'notify':
      return { ...state, notice: action.message };
    case 'setReceptionFilter':
      return { ...state, receptionFilter: action.filter };
    case 'setModelsFilter':
      return { ...state, modelsFilter: action.filter };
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
