import TaskCard from '../components/home/TaskCard';
import { TASK_LIST } from '../config/tasks';

export default function HomePage() {
  return (
    <div>
      <div className="mb-8">
        <h2 className="text-2xl font-bold text-text">수행할 작업을 선택하세요</h2>
        <p className="mt-2 text-sm text-text-secondary">
          AI가 제약 문서를 분석하고 결과를 Word 파일로 자동 생성합니다.
        </p>
      </div>

      <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {TASK_LIST.map((config) => (
          <TaskCard key={config.type} config={config} />
        ))}
      </div>
    </div>
  );
}
