import { useParams, Navigate } from 'react-router-dom';
import { useCallback, useEffect, useRef, useState } from 'react';
import toast from 'react-hot-toast';
import { TASK_CONFIGS, type TaskType } from '../config/tasks';
import { TaskProvider, useTask } from '../context/TaskContext';
import { uploadTaskFiles, runTask, getTaskResult } from '../api/taskClient';
import { subscribeTaskStatus } from '../api/sse';
import StepIndicator from '../components/task/StepIndicator';
import Step1Upload from '../components/task/Step1Upload';
import Step2Processing from '../components/task/Step2Processing';
import Step3Result from '../components/task/Step3Result';
import type { CurrentStep, FileSlotState } from '../types';

const SSE_TIMEOUT_MS = 10 * 60 * 1000; // 10 minutes

function TaskPageInner() {
  const { state, dispatch } = useTask();
  const config = TASK_CONFIGS[state.taskType];
  const [isUploading, setIsUploading] = useState(false);
  const sseTimeoutRef = useRef<ReturnType<typeof setTimeout>>();

  // Step 1 → Step 2: Upload files or skip if already uploaded and unchanged
  const handleUpload = useCallback(async () => {
    // If files are already uploaded and none changed, just navigate to Step 2
    const allUploaded = Object.values(state.files).every(
      (s) => (s as FileSlotState).uploaded,
    );
    if (allUploaded && state.sessionId) {
      dispatch({ type: 'SET_STEP', step: 2 });
      return;
    }

    if (isUploading) return; // double-click guard
    setIsUploading(true);

    const files: Record<string, File> = {};
    for (const [slot, slotState] of Object.entries(state.files)) {
      const s = slotState as FileSlotState;
      if (s.file) {
        files[slot] = s.file;
      }
    }

    try {
      const uploadRes = await uploadTaskFiles(state.taskType, files);
      dispatch({ type: 'SET_SESSION', sessionId: uploadRes.session_id });
      dispatch({ type: 'SET_STEP', step: 2 });
    } catch (e) {
      const msg = e instanceof Error ? e.message : '업로드 실패';
      toast.error(msg);
      dispatch({ type: 'FILE_ERROR', slot: '_upload', error: msg });
    } finally {
      setIsUploading(false);
    }
  }, [state.files, state.sessionId, state.taskType, dispatch, isUploading]);

  // Step 2: User clicks "시작" to begin AI processing
  const handleStartProcessing = useCallback(async (options?: { page_ranges?: string }) => {
    if (!state.sessionId) return;

    dispatch({
      type: 'START_PROCESSING',
      steps: config.processingSteps,
    });

    try {
      await runTask(state.taskType, state.sessionId, options);

      // SSE timeout guard — abort if no completion within 10 minutes
      clearTimeout(sseTimeoutRef.current);
      sseTimeoutRef.current = setTimeout(() => {
        dispatch({
          type: 'PROCESSING_ERROR',
          message: '처리 시간이 10분을 초과했습니다. 다시 시도해주세요.',
        });
      }, SSE_TIMEOUT_MS);

      subscribeTaskStatus(
        state.taskType,
        state.sessionId,
        (event) => {
          dispatch({ type: 'PROGRESS', event });
        },
        async () => {
          clearTimeout(sseTimeoutRef.current);
          dispatch({ type: 'PROCESSING_DONE' });
          try {
            const result = await getTaskResult(state.taskType, state.sessionId!);
            dispatch({
              type: 'SET_RESULT',
              result: {
                summary: result.summary || {},
                previewData: result.preview_data || result.previewData || {},
                editableText: result.editable_text || result.editableText,
                downloadReady: true,
              },
            });
          } catch (e) {
            dispatch({
              type: 'PROCESSING_ERROR',
              message: e instanceof Error ? e.message : '결과 조회 실패',
            });
          }
        },
        (errorMsg) => {
          clearTimeout(sseTimeoutRef.current);
          dispatch({ type: 'PROCESSING_ERROR', message: errorMsg });
        },
      );
    } catch (e) {
      clearTimeout(sseTimeoutRef.current);
      dispatch({
        type: 'PROCESSING_ERROR',
        message: e instanceof Error ? e.message : '처리 시작 실패',
      });
    }
  }, [state.sessionId, state.taskType, config.processingSteps, dispatch]);

  useEffect(() => {
    function handleBeforeUnload(e: BeforeUnloadEvent) {
      if (state.processing.status === 'running') {
        e.preventDefault();
      }
    }
    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => {
      window.removeEventListener('beforeunload', handleBeforeUnload);
      clearTimeout(sseTimeoutRef.current);
    };
  }, [state.processing.status]);

  return (
    <div>
      <h2 className="mb-6 text-xl font-bold text-text">{config.title}</h2>

      <StepIndicator
        currentStep={state.currentStep}
        onStepClick={(step: CurrentStep) => {
          dispatch({ type: 'SET_STEP', step });
        }}
        canNavigate={state.sessionId !== null || state.currentStep === 1}
        hasResult={state.result !== null}
      />

      {state.currentStep === 1 && (
        <Step1Upload onNext={handleUpload} isUploading={isUploading} />
      )}

      {state.currentStep === 2 && (
        <Step2Processing onStart={handleStartProcessing} />
      )}

      {state.currentStep === 3 && <Step3Result />}
    </div>
  );
}

export default function TaskPage() {
  const { taskType } = useParams<{ taskType: string }>();

  const config = TASK_CONFIGS[taskType as TaskType];
  if (!config || config.disabled) {
    return <Navigate to="/" replace />;
  }

  const slotKeys = config.uploadSlots.map((s) => s.key);

  return (
    <TaskProvider taskType={config.type} slotKeys={slotKeys}>
      <TaskPageInner />
    </TaskProvider>
  );
}
