import { useEffect, useRef } from 'react';
import { Card, Tag, Badge, Typography, Collapse } from 'antd';
import {
  BookOutlined,
  WarningOutlined,
  FormOutlined,
  CaretRightOutlined,
} from '@ant-design/icons';
import type { StructuredNoteContent } from '@/types/education';

const { Text, Paragraph } = Typography;

interface StructuredNoteProps {
  content: StructuredNoteContent;
}

/** Inline math renderer component: renders $...$ and $$...$$ as KaTeX */
function MathText({ text }: { text: string }) {
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    let cancelled = false;
    const render = async () => {
      try {
        const katex = await import('katex');
        let result = text;

        // Display math $$...$$
        result = result.replace(/\$\$([^$]+)\$\$/g, (_match, formula: string) => {
          try {
            return katex.renderToString(formula.trim(), {
              displayMode: true,
              throwOnError: false,
            });
          } catch {
            return _match;
          }
        });

        // Inline math $...$
        result = result.replace(/\$([^$]+)\$/g, (_match, formula: string) => {
          try {
            return katex.renderToString(formula.trim(), {
              displayMode: false,
              throwOnError: false,
            });
          } catch {
            return _match;
          }
        });

        if (!cancelled && ref.current) {
          ref.current.innerHTML = result;
        }
      } catch {
        if (!cancelled && ref.current) {
          ref.current.textContent = text;
        }
      }
    };
    render();
    return () => {
      cancelled = true;
    };
  }, [text]);

  return <span ref={ref} />;
}

const severityColors: Record<string, string> = {
  low: 'green',
  medium: 'gold',
  high: 'red',
};

const severityLabels: Record<string, string> = {
  low: '低',
  medium: '中',
  high: '高',
};

export default function StructuredNote({ content }: StructuredNoteProps) {
  const knowledgePoints = content?.knowledge_points ?? [];
  const difficulties = content?.difficulties ?? [];
  const exercises = content?.exercises ?? [];

  return (
    <div className="space-y-6">
      {/* Knowledge Points Section */}
      <div>
        <div className="flex items-center gap-2 mb-3">
          <BookOutlined className="text-blue-500 text-lg" />
          <Text strong className="text-lg text-gray-800">
            知识点
          </Text>
          <Badge
            count={knowledgePoints.length}
            className="!bg-blue-100 !text-blue-600"
            style={{ backgroundColor: '#DBEAFE', color: '#2563EB' }}
          />
        </div>

        {knowledgePoints.length === 0 ? (
          <div className="text-center py-8 text-gray-400">
            <Text type="secondary">暂无知识点</Text>
          </div>
        ) : (
          <div className="space-y-3">
            {knowledgePoints.map((kp) => (
              <Card
                key={kp.id}
                className="!rounded-xl border-blue-100 !bg-blue-50/50 shadow-sm"
                bodyStyle={{ padding: '16px 20px' }}
                size="small"
              >
                <div className="flex items-start gap-3">
                  <div className="flex-1">
                    <div className="flex items-center gap-2 mb-1">
                      <Text strong className="text-blue-700 text-sm">
                        {kp.title}
                      </Text>
                      {kp.confidence_level !== undefined && (
                        <Tag
                          color={
                            kp.confidence_level >= 0.7
                              ? 'green'
                              : kp.confidence_level >= 0.4
                                ? 'gold'
                                : 'red'
                          }
                          className="!text-xs !rounded-full"
                        >
                          掌握度 {Math.round(kp.confidence_level * 100)}%
                        </Tag>
                      )}
                    </div>
                    <Paragraph className="!mb-0 text-gray-600 text-sm leading-relaxed">
                      <MathText text={kp.content} />
                    </Paragraph>
                  </div>
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>

      {/* Difficulties Section */}
      <div>
        <div className="flex items-center gap-2 mb-3">
          <WarningOutlined className="text-amber-500 text-lg" />
          <Text strong className="text-lg text-gray-800">
            重难点
          </Text>
          <Badge
            count={difficulties.length}
            style={{ backgroundColor: '#FEF3C7', color: '#D97706' }}
          />
        </div>

        {difficulties.length === 0 ? (
          <div className="text-center py-8 text-gray-400">
            <Text type="secondary">暂无重难点</Text>
          </div>
        ) : (
          <div className="space-y-3">
            {difficulties.map((d) => (
              <Card
                key={d.id}
                className="!rounded-xl border-amber-200 !bg-amber-50/50 shadow-sm"
                bodyStyle={{ padding: '16px 20px' }}
                size="small"
              >
                <div className="flex items-start gap-2 mb-1">
                  <Text strong className="text-amber-700">
                    {d.description}
                  </Text>
                  {d.severity && (
                    <Tag
                      color={severityColors[d.severity] ?? 'default'}
                      className="!text-xs !rounded-full shrink-0"
                    >
                      {severityLabels[d.severity] ?? d.severity}
                    </Tag>
                  )}
                </div>
                {d.resolution && (
                  <Paragraph className="!mb-0 text-gray-600 text-sm mt-2">
                    <span className="text-green-600 font-medium">解决方法：</span>
                    <MathText text={d.resolution} />
                  </Paragraph>
                )}
              </Card>
            ))}
          </div>
        )}
      </div>

      {/* Exercises Section */}
      <div>
        <div className="flex items-center gap-2 mb-3">
          <FormOutlined className="text-green-500 text-lg" />
          <Text strong className="text-lg text-gray-800">
            练习题
          </Text>
          <Badge
            count={exercises.length}
            style={{ backgroundColor: '#DCFCE7', color: '#16A34A' }}
          />
        </div>

        {exercises.length === 0 ? (
          <div className="text-center py-8 text-gray-400">
            <Text type="secondary">暂无练习题</Text>
          </div>
        ) : (
          <Collapse
            expandIcon={({ isActive }) => (
              <CaretRightOutlined rotate={isActive ? 90 : 0} />
            )}
            className="!bg-transparent !border-0"
            items={exercises.map((ex, idx) => ({
              key: ex.id ?? String(idx),
              label: (
                <div className="flex items-center gap-2">
                  <Tag color="green" className="!rounded-full !text-xs">
                    {ex.type ?? '练习'}
                  </Tag>
                  {ex.difficulty && (
                    <Tag className="!rounded-full !text-xs">{ex.difficulty}</Tag>
                  )}
                  <Text className="text-gray-700">{ex.question}</Text>
                </div>
              ),
              children: (
                <div className="bg-green-50/50 rounded-lg p-3">
                  <Text type="secondary" className="text-xs">
                    答案：
                  </Text>
                  <Paragraph className="!mb-0 mt-1 text-gray-700 whitespace-pre-wrap">
                    {ex.answer}
                  </Paragraph>
                </div>
              ),
              className: '!rounded-xl !border !border-green-200 !mb-2 !bg-green-50/30',
            }))}
          />
        )}
      </div>
    </div>
  );
}
