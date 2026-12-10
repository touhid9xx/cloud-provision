function barColor(score: number): string {
  if (score >= 80) return "bg-red-700";
  if (score >= 60) return "bg-red-500";
  if (score >= 40) return "bg-amber-500";
  return "bg-stone-400";
}

export function RiskScoreBar({ score }: { score: number }) {
  return (
    <div className="grid gap-1.5">
      <div className="flex items-center justify-between text-sm">
        <span className="font-medium">Risk score</span>
        <span className="text-muted-foreground tabular-nums">{score} / 100</span>
      </div>
      <div className="bg-secondary h-2.5 overflow-hidden rounded-full" role="img" aria-label={`Risk score ${score} out of 100`}>
        <div className={`${barColor(score)} h-full`} style={{ width: `${score}%` }} />
      </div>
    </div>
  );
}
