import { admit } from '../../src/server/classroom-gateway.mjs';

export const runtime = 'nodejs';
export const maxDuration = 45;

export function GET(request: Request) {return admit(request);}
