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

export type SettingsAnchor = 'library' | 'docsPolicy' | null;

export interface PendingNavigation {
  screen: ScreenKey;
  depotId?: number | null;
  settingsAnchor?: SettingsAnchor;
}

export interface AppUiState {
  activeScreen: ScreenKey;
  selectedDepotId: number | null;
  settingsAnchor: SettingsAnchor;
  selectedPolicyType: string;
  notice: string | null;
  editorDirty: boolean;
  pendingNavigation: PendingNavigation | null;
  receptionFilter: ReceptionFilterState;
  modelsFilter: ModelsFilterState;
}

export type AppUiAction =
  | {
      type: 'navigate';
      screen: ScreenKey;
      depotId?: number | null;
      settingsAnchor?: SettingsAnchor;
      force?: boolean;
    }
  | { type: 'confirmPendingNavigation' }
  | { type: 'cancelPendingNavigation' }
  | { type: 'setEditorDirty'; dirty: boolean }
  | { type: 'notify'; message: string | null }
  | { type: 'setReceptionFilter'; filter: ReceptionFilterState }
  | { type: 'setModelsFilter'; filter: ModelsFilterState }
  | { type: 'setSelectedPolicyType'; typeLabel: string }
  | { type: 'clearSettingsAnchor' };

const initialState: AppUiState = {
  activeScreen: 'dashboard',
  selectedDepotId: null,
  settingsAnchor: null,
  selectedPolicyType: '',
  notice: null,
  editorDirty: false,
  pendingNavigation: null,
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

function applyNavigation(state: AppUiState, nav: PendingNavigation): AppUiState {
  const nextDepotId = nav.depotId !== undefined ? nav.depotId : state.selectedDepotId;
  const depotChanged = nextDepotId !== state.selectedDepotId;
  const screenChanged = nav.screen !== state.activeScreen;
  return {
    ...state,
    activeScreen: nav.screen,
    selectedDepotId: nextDepotId,
    settingsAnchor: nav.screen === 'settings' ? (nav.settingsAnchor ?? null) : null,
    editorDirty: screenChanged || depotChanged ? false : state.editorDirty,
    pendingNavigation: null,
  };
}

function appUiReducer(state: AppUiState, action: AppUiAction): AppUiState {
  switch (action.type) {
    case 'navigate': {
      const targetDepotId =
        action.depotId !== undefined ? action.depotId : state.selectedDepotId;
      const leavesUnsavedEditor =
        state.activeScreen === 'editor' &&
        state.editorDirty &&
        !action.force &&
        (action.screen !== 'editor' || targetDepotId !== state.selectedDepotId);
      if (leavesUnsavedEditor) {
        return {
          ...state,
          pendingNavigation: {
            screen: action.screen,
            depotId: action.depotId,
            settingsAnchor: action.settingsAnchor,
          },
        };
      }
      return applyNavigation(state, {
        screen: action.screen,
        depotId: action.depotId,
        settingsAnchor: action.settingsAnchor,
      });
    }
    case 'confirmPendingNavigation':
      if (!state.pendingNavigation) return state;
      return applyNavigation(state, state.pendingNavigation);
    case 'cancelPendingNavigation':
      return { ...state, pendingNavigation: null };
    case 'setEditorDirty':
      return { ...state, editorDirty: action.dirty };
    case 'notify':
      return { ...state, notice: action.message };
    case 'setReceptionFilter':
      return { ...state, receptionFilter: action.filter };
    case 'setModelsFilter':
      return { ...state, modelsFilter: action.filter };
    case 'setSelectedPolicyType':
      return { ...state, selectedPolicyType: action.typeLabel };
    case 'clearSettingsAnchor':
      return { ...state, settingsAnchor: null };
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
