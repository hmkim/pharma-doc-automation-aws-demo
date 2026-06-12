import type { TaskType } from '../config/tasks';

// --- File upload ---

export interface FileSlotState {
  file: File | null;
  uploaded: boolean;
  error: string | null;
}

// --- Processing ---

export type StepStatus = 'pending' | 'running' | 'done' | 'error';

export interface ProcessingStep {
  label: string;
  status: StepStatus;
  detail?: string;
}

export interface ProcessingState {
  status: 'idle' | 'running' | 'done' | 'error';
  steps: ProcessingStep[];
  progress: number;
  elapsedSeconds: number;
  errorMessage?: string;
}

// --- Result ---

export interface TaskResult {
  summary: Record<string, string | number>;
  previewData: any;
  editableText?: string;
  downloadReady: boolean;
}

// --- Upload response (new task API) ---

export interface TaskUploadResponse {
  session_id: string;
  files: { slot: string; filename: string; size: number }[];
}

// --- Upload response (legacy structure extractor) ---

export interface UploadResponse {
  session_id: string;
  filename: string;
  file_size: number;
  page_count: number;
  pages: PageInfo[];
}

// --- SSE events ---

export interface TaskProgressEvent {
  step: number;
  label: string;
  status: StepStatus;
  detail?: string;
  progress: number;
}

// --- Task state ---

export type CurrentStep = 1 | 2 | 3;

export interface TaskState {
  taskType: TaskType;
  currentStep: CurrentStep;
  sessionId: string | null;
  files: Record<string, FileSlotState>;
  processing: ProcessingState;
  result: TaskResult | null;
}

// --- Re-export legacy types for existing components ---

export interface PageInfo {
  page_num: number;
  width: number;
  height: number;
}

export interface Bbox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface Structure {
  index: number;
  name: string;
  page: number;
  bbox: Bbox;
  crop_path: string;
  size: number;
  description: StructureDescription | null;
}

export interface StructureDescription {
  compound_name: string;
  compound_name_ko: string;
  molecular_formula: string;
  functional_groups: string;
  description: string;
}

export interface DetectResponse {
  session_id: string;
  page_num: number;
  detected_count: number;
  structures: Structure[];
}
