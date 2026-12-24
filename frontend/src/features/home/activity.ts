import type { AdminOverview } from './api'

type Activity = AdminOverview['activity'][number]

/** Actions of ops.audit_logs, as the end of "Lê Thu Hà …"; the name of the subject follows. */
const VERBS: Record<string, string> = {
  'user.create': 'đã tạo tài khoản',
  'user.update': 'đã sửa thông tin của',
  'user.roles': 'đã đổi vai trò của',
  'user.disable': 'đã vô hiệu hóa tài khoản',
  'user.enable': 'đã kích hoạt lại tài khoản',
  'user.password_reset': 'đã cấp lại mật khẩu cho',
  'user.import': 'đã nhập người dùng từ tệp',
  'department.create': 'đã thêm phòng ban',
  'department.update': 'đã sửa phòng ban',
  'job_title.create': 'đã thêm chức danh',
  'job_title.update': 'đã sửa chức danh',
  'user_group.create': 'đã tạo nhóm',
  'user_group.update': 'đã sửa nhóm',
  'user_group.delete': 'đã xóa nhóm',
  'user_group.members': 'đã đổi thành viên nhóm',
  'certificate_settings.update': 'đã sửa mẫu chứng chỉ',
}

/** An action the web does not know yet still shows. */
export function verbOf(activity: Pick<Activity, 'action'>): string {
  return VERBS[activity.action] ?? 'đã thay đổi'
}
