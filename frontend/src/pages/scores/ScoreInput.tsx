import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import dayjs from 'dayjs';
import {
  Card,
  Form,
  Input,
  InputNumber,
  Select,
  DatePicker,
  Button,
  Tabs,
  Upload,
  Table,
  Progress,
  message,
  Space,
  Typography,
  Tag,
} from 'antd';
import {
  InboxOutlined,
  UploadOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  ArrowLeftOutlined,
} from '@ant-design/icons';
import type { UploadFile } from 'antd/es/upload/interface';
import type { ColumnsType } from 'antd/es/table';
import * as XLSX from 'xlsx';
import { useScoresStore } from '@/stores/scoresStore';
import { listUsers } from '@/api/users';
import { SUBJECT_LIST, EXAM_TYPE_LABELS } from '@/utils/constants';
import { validateScore } from '@/utils/validation';
import type { ScoreCreate, UserResponse, BatchImportResult } from '@/types/api';

const { Text } = Typography;
const { Dragger } = Upload;

// ── Exam type options ─────────────────────────────────────────────
const EXAM_TYPE_OPTIONS = Object.entries(EXAM_TYPE_LABELS)
  .filter(([v]) => v !== 'other')
  .map(([value, label]) => ({ value, label }));

// ── Preview row type ──────────────────────────────────────────────
interface PreviewRow {
  key: number;
  index: number;
  student_name?: string;
  subject_name?: string;
  exam_type?: string;
  score_value: number;
  total_score: number;
  exam_date?: string;
  term?: string;
  grade_rank?: number;
  valid: boolean;
  error?: string;
}

export default function ScoreInput() {
  const navigate = useNavigate();
  const { createScore, batchCreate } = useScoresStore();

  // ── Student data ───────────────────────────────────────────────
  const [students, setStudents] = useState<UserResponse[]>([]);
  const [studentsLoading, setStudentsLoading] = useState(false);

  useEffect(() => {
    const loadStudents = async () => {
      setStudentsLoading(true);
      try {
        const res = await listUsers({ role: 'student', page_size: 500 });
        setStudents(res.items);
      } catch {
        // ignore
      } finally {
        setStudentsLoading(false);
      }
    };
    loadStudents();
  }, []);

  // ── Tab 1: Single entry form ───────────────────────────────────
  const [form] = Form.useForm();
  const [submitting, setSubmitting] = useState(false);

  const handleSingleSubmit = async (values: Record<string, unknown>) => {
    const scoreValue = values.score_value as number;
    const totalScore = (values.total_score as number) ?? 100;
    const validation = validateScore(scoreValue, totalScore);
    if (!validation.valid) {
      message.error(validation.message);
      return;
    }

    setSubmitting(true);
    const data: ScoreCreate = {
      student_id: values.student_id as number,
      subject_id: values.subject_id as number,
      exam_type: (values.exam_type as string) || 'quiz',
      score_value: scoreValue,
      total_score: totalScore,
      exam_date: values.exam_date
        ? dayjs(values.exam_date as string).format('YYYY-MM-DD')
        : dayjs().format('YYYY-MM-DD'),
      term: (values.term as string) || '',
      grade_rank: values.grade_rank as number | undefined,
    };

    const ok = await createScore(data);
    setSubmitting(false);
    if (ok) {
      message.success('成绩录入成功');
      form.resetFields();
    } else {
      message.error('录入失败，请重试');
    }
  };

  // ── Tab 2: Batch import ────────────────────────────────────────
  const [fileList, setFileList] = useState<UploadFile[]>([]);
  const [previewData, setPreviewData] = useState<PreviewRow[]>([]);
  const [allParsedData, setAllParsedData] = useState<ScoreCreate[]>([]);
  const [importing, setImporting] = useState(false);
  const [importProgress, setImportProgress] = useState(0);
  const [importResult, setImportResult] = useState<BatchImportResult | null>(null);

  // Parse Excel/CSV file
  const parseFile = (file: File): Promise<Record<string, unknown>[]> => {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = (e) => {
        try {
          const data = new Uint8Array(e.target?.result as ArrayBuffer);
          const workbook = XLSX.read(data, { type: 'array' });
          const sheetName = workbook.SheetNames[0];
          const sheet = workbook.Sheets[sheetName];
          const jsonData = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
            defval: '',
          });
          resolve(jsonData);
        } catch (err) {
          reject(err);
        }
      };
      reader.onerror = reject;
      reader.readAsArrayBuffer(file);
    });
  };

  // Validate and map parsed rows
  const mapParsedRows = (
    rows: Record<string, unknown>[],
  ): { previewRows: PreviewRow[]; scoreData: ScoreCreate[]; validCount: number; errorCount: number } => {
    const previewRows: PreviewRow[] = [];
    const scoreData: ScoreCreate[] = [];
    let validCount = 0;
    let errorCount = 0;

    rows.forEach((row, idx) => {
      const errors: string[] = [];

      // Try to match student name or ID
      const studentNameOrId = (row['姓名'] || row['student_name'] || row['学生'] || '') as string;
      const studentNumber = (row['学号'] || row['student_number'] || '') as string;
      let studentId: number | undefined;

      // Match by student number first, then by name
      const matchedStudent = studentNumber
        ? students.find((s) => s.student_number === studentNumber)
        : studentNameOrId
          ? students.find(
              (s) =>
                s.real_name === studentNameOrId ||
                s.username === studentNameOrId ||
                String(s.id) === String(studentNameOrId),
            )
          : undefined;

      if (matchedStudent) {
        studentId = matchedStudent.id;
        previewRows.push({
          key: idx,
          index: idx + 1,
          student_name: matchedStudent.real_name,
        });
      } else {
        errors.push(`未找到学生: "${studentNameOrId || studentNumber || '(空)'}"`);
        previewRows.push({
          key: idx,
          index: idx + 1,
          student_name: studentNameOrId || '(空)',
        });
      }

      // Subject
      const subjectName = (row['学科'] || row['subject'] || row['subject_name'] || '') as string;
      const matchedSubject = SUBJECT_LIST.find(
        (s) => s.name === subjectName || String(s.id) === String(subjectName),
      );
      const subjectId = matchedSubject?.id;
      if (!subjectId) {
        errors.push(`未知学科: "${subjectName || '(空)'}"`);
      }

      // Score
      const scoreValue = Number(row['成绩'] || row['score'] || row['score_value'] || 0);
      const totalScore = Number(row['总分'] || row['total_score'] || row['total'] || 100);
      if (isNaN(scoreValue) || scoreValue < 0) {
        errors.push('成绩无效');
      }
      if (scoreValue > totalScore) {
        errors.push('成绩不能超过总分');
      }

      // Exam type
      const examTypeRaw = (row['考试类型'] || row['exam_type'] || 'quiz') as string;
      const examType = EXAM_TYPE_LABELS[examTypeRaw] ? examTypeRaw : 'quiz';

      // Date
      const examDateRaw = row['考试日期'] || row['exam_date'] || row['date'];
      const examDate = examDateRaw
        ? dayjs(examDateRaw as string).format('YYYY-MM-DD')
        : dayjs().format('YYYY-MM-DD');

      const term = (row['学期'] || row['term'] || '') as string;
      const gradeRank = Number(row['排名'] || row['grade_rank'] || row['rank']) || undefined;

      // Compile preview
      const previewRow: PreviewRow = {
        key: idx,
        index: idx + 1,
        student_name: previewRows[idx]?.student_name || studentNameOrId || '(空)',
        subject_name: matchedSubject?.name || subjectName || '(空)',
        exam_type: EXAM_TYPE_LABELS[examType] || examType,
        score_value: scoreValue,
        total_score: totalScore,
        exam_date: examDate,
        term: term,
        grade_rank: gradeRank,
        valid: errors.length === 0 && !!studentId && !!subjectId,
        error: errors.join('; '),
      };

      previewRows[idx] = previewRow;

      if (previewRow.valid) {
        validCount++;
        scoreData.push({
          student_id: studentId!,
          subject_id: subjectId!,
          exam_type: examType,
          score_value: scoreValue,
          total_score: totalScore,
          exam_date: examDate,
          term: term,
          grade_rank: gradeRank,
        });
      } else {
        errorCount++;
      }
    });

    return { previewRows, scoreData, validCount, errorCount };
  };

  // Handle file upload
  const handleFileChange = async (info: { file: UploadFile; fileList: UploadFile[] }) => {
    setFileList(info.fileList);
    setImportResult(null);

    const file = info.file.originFileObj;
    if (!file) return;

    try {
      const rows = await parseFile(file);
      const { previewRows, scoreData, validCount, errorCount } = mapParsedRows(rows);
      setPreviewData(previewRows);
      setAllParsedData(scoreData);
      message.info(`解析完成: ${validCount} 条有效, ${errorCount} 条异常`);
    } catch {
      message.error('文件解析失败，请检查文件格式');
    }
  };

  // Confirm import
  const handleConfirmImport = async () => {
    if (allParsedData.length === 0) {
      message.warning('没有可导入的有效数据');
      return;
    }

    setImporting(true);
    setImportProgress(0);

    try {
      const result = await batchCreate(allParsedData);
      setImportProgress(100);
      setImportResult({
        total_submitted: allParsedData.length,
        created: result.created,
        errors: result.errors,
        items: [],
        error_details: [],
      });
      if (result.errors === 0) {
        message.success(`成功导入 ${result.created} 条成绩记录`);
      } else {
        message.warning(`导入完成: 成功 ${result.created} 条, 失败 ${result.errors} 条`);
      }
    } catch {
      message.error('批量导入失败');
    } finally {
      setImporting(false);
    }
  };

  // ── Preview table columns ──────────────────────────────────────
  const previewColumns: ColumnsType<PreviewRow> = [
    {
      title: '#',
      dataIndex: 'index',
      key: 'index',
      width: 50,
    },
    {
      title: '验证',
      key: 'valid',
      width: 60,
      render: (_: unknown, record: PreviewRow) =>
        record.valid ? (
          <CheckCircleOutlined className="text-emerald-500 text-base" />
        ) : (
          <CloseCircleOutlined className="text-red-500 text-base" />
        ),
    },
    {
      title: '学生',
      dataIndex: 'student_name',
      key: 'student_name',
      width: 100,
    },
    {
      title: '学科',
      dataIndex: 'subject_name',
      key: 'subject_name',
      width: 80,
    },
    {
      title: '考试类型',
      dataIndex: 'exam_type',
      key: 'exam_type',
      width: 80,
    },
    {
      title: '成绩',
      dataIndex: 'score_value',
      key: 'score_value',
      width: 70,
    },
    {
      title: '总分',
      dataIndex: 'total_score',
      key: 'total_score',
      width: 70,
    },
    {
      title: '日期',
      dataIndex: 'exam_date',
      key: 'exam_date',
      width: 110,
    },
    {
      title: '错误信息',
      dataIndex: 'error',
      key: 'error',
      ellipsis: true,
      render: (err: string) =>
        err ? <Text className="text-red-500 text-xs">{err}</Text> : <Text className="text-slate-300">-</Text>,
    },
  ];

  // ── Render ─────────────────────────────────────────────────────
  return (
    <div className="p-6 space-y-4 animate-fade-in">
      {/* Page header */}
      <div className="flex items-center gap-4">
        <Button
          icon={<ArrowLeftOutlined />}
          onClick={() => navigate('/scores/list')}
          type="text"
        />
        <div>
          <Text strong className="text-xl text-slate-800">成绩录入</Text>
          <p className="text-slate-400 text-sm mt-1">单个录入或批量导入学生成绩</p>
        </div>
      </div>

      <Tabs
        defaultActiveKey="single"
        className="score-input-tabs"
        items={[
          // ── Tab 1: Single Entry ──────────────────────────────────
          {
            key: 'single',
            label: '单个录入',
            children: (
              <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: 24 }}>
                <Form
                  form={form}
                  layout="vertical"
                  onFinish={handleSingleSubmit}
                  initialValues={{
                    total_score: 100,
                    exam_type: 'quiz',
                    exam_date: dayjs(),
                  }}
                  className="max-w-2xl"
                >
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-0">
                    <Form.Item
                      label="学生"
                      name="student_id"
                      rules={[{ required: true, message: '请选择学生' }]}
                    >
                      <Select
                        showSearch
                        placeholder="搜索并选择学生"
                        loading={studentsLoading}
                        filterOption={(input, option) =>
                          (option?.label as string)?.toLowerCase().includes(input.toLowerCase())
                        }
                        options={students.map((s) => ({
                          label: `${s.real_name} (${s.student_number ?? s.username})`,
                          value: s.id,
                        }))}
                      />
                    </Form.Item>

                    <Form.Item
                      label="学科"
                      name="subject_id"
                      rules={[{ required: true, message: '请选择学科' }]}
                    >
                      <Select
                        placeholder="选择学科"
                        options={SUBJECT_LIST.map((s) => ({ label: s.name, value: s.id }))}
                      />
                    </Form.Item>

                    <Form.Item
                      label="考试类型"
                      name="exam_type"
                      rules={[{ required: true, message: '请选择考试类型' }]}
                    >
                      <Select placeholder="选择考试类型" options={EXAM_TYPE_OPTIONS} />
                    </Form.Item>

                    <Form.Item
                      label="考试成绩"
                      name="score_value"
                      rules={[{ required: true, message: '请输入成绩' }]}
                    >
                      <InputNumber
                        min={0}
                        placeholder="得分"
                        style={{ width: '100%' }}
                      />
                    </Form.Item>

                    <Form.Item
                      label="总分"
                      name="total_score"
                      rules={[{ required: true, message: '请输入总分' }]}
                    >
                      <InputNumber
                        min={0}
                        placeholder="满分"
                        style={{ width: '100%' }}
                      />
                    </Form.Item>

                    <Form.Item
                      label="考试日期"
                      name="exam_date"
                      rules={[{ required: true, message: '请选择日期' }]}
                    >
                      <DatePicker style={{ width: '100%' }} />
                    </Form.Item>

                    <Form.Item label="学期" name="term">
                      <Input placeholder="例如: 2024-2025-1" />
                    </Form.Item>

                    <Form.Item label="排名" name="grade_rank">
                      <InputNumber min={1} placeholder="年级排名(可选)" style={{ width: '100%' }} />
                    </Form.Item>
                  </div>

                  <Form.Item>
                    <Button type="primary" htmlType="submit" loading={submitting} size="large">
                      提交录入
                    </Button>
                  </Form.Item>
                </Form>
              </Card>
            ),
          },

          // ── Tab 2: Batch Import ──────────────────────────────────
          {
            key: 'batch',
            label: '批量导入',
            children: (
              <div className="space-y-4">
                {/* Upload area */}
                <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: 24 }}>
                  <Dragger
                    name="file"
                    multiple={false}
                    fileList={fileList}
                    onChange={handleFileChange}
                    beforeUpload={() => false}
                    accept=".xlsx,.xls,.csv"
                    showUploadList={{ showRemoveIcon: true }}
                  >
                    <p className="text-4xl text-blue-400 mb-4">
                      <InboxOutlined />
                    </p>
                    <p className="text-base text-slate-700">点击或拖拽文件到此区域上传</p>
                    <p className="text-sm text-slate-400 mt-1">支持 .xlsx, .csv 格式</p>
                  </Dragger>
                </Card>

                {/* Preview table */}
                {previewData.length > 0 && (
                  <Card
                    className="!rounded-xl border-0 shadow-sm"
                    title={
                      <Space>
                        <Text strong>数据预览</Text>
                        <Tag color="blue">
                          共 {previewData.length} 条
                        </Tag>
                        <Tag color="emerald">
                          有效{' '}
                          {previewData.filter((r) => r.valid).length} 条
                        </Tag>
                        {previewData.filter((r) => !r.valid).length > 0 && (
                          <Tag color="red">
                            异常{' '}
                            {previewData.filter((r) => !r.valid).length} 条
                          </Tag>
                        )}
                      </Space>
                    }
                    bodyStyle={{ padding: 0 }}
                  >
                    <Table
                      columns={previewColumns}
                      dataSource={previewData.slice(0, 10)}
                      rowKey="key"
                      size="small"
                      scroll={{ x: 750 }}
                      pagination={false}
                      onRow={(record) => ({
                        className: !record.valid ? 'bg-red-50' : '',
                      })}
                      locale={{
                        emptyText: <Text className="text-slate-400">暂无预览数据</Text>,
                      }}
                    />
                    {previewData.length > 10 && (
                      <div className="p-3 text-center text-slate-400 text-sm border-t border-slate-100">
                        仅显示前 10 条，共 {previewData.length} 条
                      </div>
                    )}
                  </Card>
                )}

                {/* Confirm import button */}
                {previewData.length > 0 && (
                  <div className="flex items-center gap-4">
                    <Button
                      type="primary"
                      size="large"
                      icon={<UploadOutlined />}
                      onClick={handleConfirmImport}
                      loading={importing}
                      disabled={allParsedData.length === 0}
                    >
                      确认导入 ({allParsedData.length} 条有效数据)
                    </Button>
                    <Button
                      onClick={() => {
                        setFileList([]);
                        setPreviewData([]);
                        setAllParsedData([]);
                        setImportResult(null);
                      }}
                    >
                      清除
                    </Button>
                  </div>
                )}

                {/* Import progress */}
                {importing && (
                  <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: 24 }}>
                    <div className="text-center space-y-3">
                      <Text className="text-slate-600">正在导入数据...</Text>
                      <Progress percent={importProgress} status="active" />
                    </div>
                  </Card>
                )}

                {/* Import result */}
                {importResult && !importing && (
                  <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: 24 }}>
                    <div className="space-y-3">
                      <div className="flex items-center gap-2">
                        <CheckCircleOutlined className="text-emerald-500 text-xl" />
                        <Text strong className="text-lg">
                          导入完成
                        </Text>
                      </div>
                      <div className="grid grid-cols-2 gap-4">
                        <div className="p-4 bg-emerald-50 rounded-xl text-center">
                          <Text className="text-emerald-600 text-2xl font-bold">
                            {importResult.created}
                          </Text>
                          <p className="text-emerald-500 text-sm mt-1">成功导入</p>
                        </div>
                        <div className="p-4 bg-red-50 rounded-xl text-center">
                          <Text
                            className={`text-2xl font-bold ${importResult.errors > 0 ? 'text-red-500' : 'text-slate-300'}`}
                          >
                            {importResult.errors}
                          </Text>
                          <p className="text-red-400 text-sm mt-1">失败</p>
                        </div>
                      </div>
                      <Button
                        type="primary"
                        onClick={() => navigate('/scores/list')}
                      >
                        返回成绩列表
                      </Button>
                    </div>
                  </Card>
                )}
              </div>
            ),
          },
        ]}
      />
    </div>
  );
}
