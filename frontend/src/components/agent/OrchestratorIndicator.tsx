import clsx from 'clsx';
import type { OrchestrationPhase } from '@/types/agent';
import { PHASE_LABELS, PHASE_COLORS } from '@/utils/constants';

interface OrchestratorIndicatorProps {
  currentPhase: OrchestrationPhase | null;
  isActive?: boolean;
}

const allPhases: OrchestrationPhase[] = [
  { phase: 'classifying', status: 'pending' },
  { phase: 'planning', status: 'pending' },
  { phase: 'routing', status: 'pending' },
  { phase: 'aggregating', status: 'pending' },
  { phase: 'arbitrating', status: 'pending' },
];

export default function OrchestratorIndicator({
  currentPhase,
  isActive = false,
}: OrchestratorIndicatorProps) {
  return (
    <div className="bg-white rounded-lg border border-slate-200 p-3">
      <div className="flex items-center gap-2 mb-2">
        <div
          className={clsx('w-2 h-2 rounded-full', {
            'animate-pulse-dot bg-green-500': isActive,
            'bg-slate-300': !isActive,
          })}
        />
        <span className="text-xs font-semibold text-slate-600">
          元编排器状态
        </span>
        {isActive && (
          <span className="text-xs text-green-600">运行中</span>
        )}
      </div>

      <div className="flex items-center gap-1">
        {allPhases.map((phase, idx) => {
          const isCurrent = currentPhase?.phase === phase.phase;
          const isCompleted = currentPhase
            ? allPhases.findIndex((p) => p.phase === currentPhase.phase) > idx
            : false;
          const color = PHASE_COLORS[phase.phase];

          return (
            <div key={phase.phase} className="flex items-center gap-1">
              {idx > 0 && (
                <div className="w-3 h-px bg-slate-300 flex-shrink-0" />
              )}
              <div
                className="flex flex-col items-center"
                title={PHASE_LABELS[phase.phase]}
              >
                <div
                  className={clsx(
                    'w-3 h-3 rounded-full transition-all duration-300',
                    {
                      'bg-slate-200': !isCurrent && !isCompleted,
                    },
                  )}
                  style={{
                    backgroundColor:
                      isCurrent || isCompleted ? color : undefined,
                    boxShadow: isCurrent ? `0 0 6px ${color}` : undefined,
                    animation: isCurrent ? 'pulseDot 1.5s infinite' : undefined,
                  }}
                />
                <span className="text-[10px] text-slate-400 mt-1 whitespace-nowrap">
                  {PHASE_LABELS[phase.phase].slice(0, 2)}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
