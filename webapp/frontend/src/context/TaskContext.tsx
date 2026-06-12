import { createContext, useContext, useReducer, type ReactNode } from 'react';
import type { TaskType } from '../config/tasks';
import type { TaskState, FileSlotState, ProcessingStep, TaskResult, CurrentStep, TaskProgressEvent } from '../types';

// --- Actions ---

type Action =
  | { type: 'INIT'; taskType: TaskType; slotKeys: string[] }
  | { type: 'SET_FILE'; slot: string; file: File }
  | { type: 'CLEAR_FILE'; slot: string }
  | { type: 'FILE_ERROR'; slot: string; error: string }
  | { type: 'SET_SESSION'; sessionId: string }
  | { type: 'SET_STEP'; step: CurrentStep }
  | { type: 'START_PROCESSING'; steps: string[] }
  | { type: 'PROGRESS'; event: TaskProgressEvent }
  | { type: 'PROCESSING_DONE' }
  | { type: 'PROCESSING_ERROR'; message: string }
  | { type: 'SET_RESULT'; result: TaskResult }
  | { type: 'TICK_ELAPSED' }
  | { type: 'RESET' };

// --- Initial state ---

function createInitialState(taskType: TaskType, slotKeys: string[]): TaskState {
  const files: Record<string, FileSlotState> = {};
  for (const key of slotKeys) {
    files[key] = { file: null, uploaded: false, error: null };
  }
  return {
    taskType,
    currentStep: 1,
    sessionId: null,
    files,
    processing: {
      status: 'idle',
      steps: [],
      progress: 0,
      elapsedSeconds: 0,
    },
    result: null,
  };
}

// --- Reducer ---

function taskReducer(state: TaskState, action: Action): TaskState {
  switch (action.type) {
    case 'INIT':
      return createInitialState(action.taskType, action.slotKeys);

    case 'SET_FILE':
      return {
        ...state,
        files: {
          ...state.files,
          [action.slot]: { file: action.file, uploaded: false, error: null },
        },
      };

    case 'CLEAR_FILE':
      return {
        ...state,
        files: {
          ...state.files,
          [action.slot]: { file: null, uploaded: false, error: null },
        },
      };

    case 'FILE_ERROR':
      return {
        ...state,
        files: {
          ...state.files,
          [action.slot]: { ...state.files[action.slot], error: action.error },
        },
      };

    case 'SET_SESSION':
      return {
        ...state,
        sessionId: action.sessionId,
        files: Object.fromEntries(
          Object.entries(state.files).map(([k, v]) => [k, { ...(v as FileSlotState), uploaded: true }])
        ),
      };

    case 'SET_STEP':
      return { ...state, currentStep: action.step };

    case 'START_PROCESSING': {
      const steps: ProcessingStep[] = action.steps.map((label) => ({
        label,
        status: 'pending',
      }));
      return {
        ...state,
        currentStep: 2,
        processing: { status: 'running', steps, progress: 0, elapsedSeconds: 0 },
      };
    }

    case 'PROGRESS': {
      const { event } = action;
      const steps = state.processing.steps.map((s, i) => {
        if (i === event.step - 1) {
          return { label: s.label, status: event.status, detail: event.detail };
        }
        return s;
      });
      return {
        ...state,
        processing: {
          ...state.processing,
          steps,
          progress: event.progress,
        },
      };
    }

    case 'PROCESSING_DONE': {
      // Mark all remaining pending steps as done
      const doneSteps = state.processing.steps.map((s) =>
        s.status === 'pending' || s.status === 'running'
          ? { ...s, status: 'done' as const }
          : s
      );
      return {
        ...state,
        processing: { ...state.processing, status: 'done', progress: 100, steps: doneSteps },
      };
    }

    case 'PROCESSING_ERROR':
      return {
        ...state,
        processing: {
          ...state.processing,
          status: 'error',
          errorMessage: action.message,
        },
      };

    case 'SET_RESULT':
      return { ...state, currentStep: 3, result: action.result };

    case 'TICK_ELAPSED':
      return {
        ...state,
        processing: {
          ...state.processing,
          elapsedSeconds: state.processing.elapsedSeconds + 1,
        },
      };

    case 'RESET':
      return createInitialState(
        state.taskType,
        Object.keys(state.files)
      );

    default:
      return state;
  }
}

// --- Context ---

interface TaskContextValue {
  state: TaskState;
  dispatch: React.Dispatch<Action>;
}

const TaskContext = createContext<TaskContextValue | null>(null);

export function TaskProvider({
  taskType,
  slotKeys,
  children,
}: {
  taskType: TaskType;
  slotKeys: string[];
  children: ReactNode;
}) {
  const [state, dispatch] = useReducer(
    taskReducer,
    { taskType, slotKeys },
    ({ taskType, slotKeys }) => createInitialState(taskType, slotKeys)
  );

  return (
    <TaskContext.Provider value={{ state, dispatch }}>
      {children}
    </TaskContext.Provider>
  );
}

export function useTask() {
  const ctx = useContext(TaskContext);
  if (!ctx) throw new Error('useTask must be used within TaskProvider');
  return ctx;
}
