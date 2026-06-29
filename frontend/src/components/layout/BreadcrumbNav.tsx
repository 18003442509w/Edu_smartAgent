import { useMemo } from 'react';
import { useLocation, Link } from 'react-router-dom';
import { Breadcrumb } from 'antd';

const routeLabels: Record<string, string> = {
  dashboard: '仪表盘',
  teaching: '智能教学',
  session: '教学会话',
  exercises: '练习中心',
  'learning-path': '学习路径',
  history: '历史记录',
  notes: '智慧笔记',
  upload: '上传笔记',
  browse: '浏览笔记',
  flashcards: '闪卡复习',
  mindmap: '思维导图',
  search: '搜索笔记',
  analytics: '数据分析',
  student: '学生分析',
  class: '班级分析',
  grade: '年级概览',
  'early-warning': '早期预警',
  scores: '成绩管理',
  list: '成绩列表',
  input: '成绩录入',
  visualize: '成绩可视化',
  export: '成绩导出',
  users: '用户管理',
  roles: '角色管理',
  classes: '班级管理',
  metrics: '系统指标',
  retrieval: '检索质量',
  agents: '智能体性能',
  quality: '内容质量',
};

export default function BreadcrumbNav() {
  const location = useLocation();

  const items = useMemo(() => {
    const segments = location.pathname.split('/').filter(Boolean);

    if (segments.length === 0) return [{ title: '首页' }];

    let currentPath = '';
    return segments.map((segment, index) => {
      currentPath += `/${segment}`;
      const label = routeLabels[segment] || segment;
      const isLast = index === segments.length - 1;

      return {
        title: isLast ? label : <Link to={currentPath}>{label}</Link>,
      };
    });
  }, [location.pathname]);

  return <Breadcrumb items={items} className="text-sm" />;
}
