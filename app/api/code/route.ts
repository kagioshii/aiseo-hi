import { promises as fs } from 'fs';
import path from 'path';
import { NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';

export async function GET() {
  const getFileContent = async (filename: string) => {
    try {
      return await fs.readFile(path.join(process.cwd(), filename), 'utf8');
    } catch (e: any) {
      return `Error reading file ${filename}: ${e.message}`;
    }
  };

  const files = {
    'admin_ui.py': await getFileContent('frictionless-core/admin_ui.py'),
    'audit_dashboard.py': await getFileContent('frictionless-core/audit_dashboard.py'),
    'main.py': await getFileContent('frictionless-core/app/main.py'),
    'database.py': await getFileContent('frictionless-core/app/database.py'),
    'config.py': await getFileContent('frictionless-core/app/config.py'),
    'cache.py': await getFileContent('frictionless-core/app/cache.py'),
    'services.py': await getFileContent('frictionless-core/app/services.py'),
    'models.py': await getFileContent('frictionless-core/app/models.py'),
    'requirements.txt': await getFileContent('frictionless-core/requirements.txt'),
    '.env': await getFileContent('frictionless-core/.env'),
    'README.md': await getFileContent('frictionless-core/README.md'),
  };

  return NextResponse.json(files);
}
