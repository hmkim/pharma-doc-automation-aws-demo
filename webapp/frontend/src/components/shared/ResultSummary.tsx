interface Props {
  items: { label: string; value: string | number }[];
}

export default function ResultSummary({ items }: Props) {
  return (
    <div className="rounded-lg border border-border bg-bg/50 p-4">
      <h3 className="mb-3 text-sm font-semibold text-text-secondary">결과 요약</h3>
      <div className="flex flex-wrap gap-x-8 gap-y-2">
        {items.map((item) => (
          <div key={item.label} className="flex items-baseline gap-2">
            <span className="text-sm text-text-secondary">{item.label}:</span>
            <span className="text-sm font-semibold text-text">{item.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
