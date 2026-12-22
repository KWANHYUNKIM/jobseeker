/** 입력 폼의 칸 순서·이름·id — 목차·칸·요약이 같이 쓴다. */
export const SECTION_ORDER = ['contact', 'intro', 'career', 'project', 'skill', 'edu'] as const
export type FormSection = (typeof SECTION_ORDER)[number]
export const FORM_SECTION_LABEL: Record<FormSection, string> = { contact: '연락처', intro: '소개', career: '경력', project: '프로젝트', skill: '기술', edu: '학력·자격' }
export const sectionId = (uid: string, s: FormSection) => `${uid}-sec-${s}`
