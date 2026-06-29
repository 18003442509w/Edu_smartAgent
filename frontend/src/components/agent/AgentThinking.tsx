import { useState } from 'react';
import { Collapse, Tag } from 'antd';
import { RobotOutlined, ToolOutlined, RightOutlined } from '@ant-design/icons';

interface AgentThinkingProps {
  thinking: string;
  agentId?: string;
  skillInvocations?: { skill: string; tool: string; args?: string }[];
}

export default function AgentThinking({
  thinking,
  agentId,
  skillInvocations,
}: AgentThinkingProps) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="mb-3">
      <div
        className="flex items-center gap-2 cursor-pointer select-none text-sm text-purple-600 hover:text-purple-700 transition-colors"
        onClick={() => setExpanded(!expanded)}
      >
        <RobotOutlined />
        <span className="font-medium">思考过程</span>
        {agentId && <Tag color="purple" className="text-xs">{agentId}</Tag>}
        <RightOutlined
          className={`text-xs transition-transform ${expanded ? 'rotate-90' : ''}`}
        />
      </div>

      {expanded && (
        <div className="mt-2 p-3 bg-purple-50 rounded-lg border border-purple-200 animate-fade-in">
          <p className="text-sm text-slate-700 whitespace-pre-wrap leading-relaxed">
            {thinking}
          </p>

          {skillInvocations && skillInvocations.length > 0 && (
            <div className="mt-3 pt-3 border-t border-purple-200">
              <div className="flex items-center gap-1 text-xs text-purple-500 mb-2">
                <ToolOutlined />
                <span>技能调用</span>
              </div>
              <div className="space-y-1">
                {skillInvocations.map((inv, idx) => (
                  <div
                    key={idx}
                    className="flex items-center gap-2 text-xs text-slate-600 bg-white/60 rounded px-2 py-1"
                  >
                    <Tag color="blue" className="text-[10px] leading-none">
                      {inv.skill}
                    </Tag>
                    <span>{inv.tool}</span>
                    {inv.args && (
                      <span className="text-slate-400 truncate max-w-[200px]">
                        {inv.args}
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
