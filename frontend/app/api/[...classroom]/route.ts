import { proxy } from '../../../src/server/classroom-gateway.mjs';

export const runtime = 'nodejs';
export const maxDuration = 60;
async function handle(request: Request, {params}: {params: Promise<{classroom:string[]}>}) {
  return proxy(request, (await params).classroom);
}
export {handle as GET,handle as HEAD,handle as POST,handle as PUT,handle as PATCH,handle as DELETE};
