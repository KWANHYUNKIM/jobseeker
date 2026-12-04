import { AuthView } from '../../features/account/components/AuthView'
import { MyView } from '../../features/account/components/MyView'
import { SocialSignupView } from '../../features/account/components/SocialSignupView'
import { useRoute } from '../../utils/navigation'

/** `/login`·`/signup`(회원) · `/signup/social`(첫 간편로그인 동의) · `/me`(내 정보·계정). 혼자 보는 화면이라 색인하지 않는다. */
export function AccountPage({ seg }: { seg: string }) {
  const sub = useRoute().seg[1]
  if (seg === 'me') return <MyView />
  if (seg === 'signup' && sub === 'social') return <SocialSignupView />
  return <AuthView mode={seg === 'signup' ? 'signup' : 'login'} />
}
