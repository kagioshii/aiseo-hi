import { promises as fs } from 'fs';
import path from 'path';
import CodeViewer from '@/components/CodeViewer';

export default async function Page() {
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

  return (
    <div className="min-h-screen bg-[#0A0A0B] text-neutral-50 p-6 md:p-12 selection:bg-neutral-800 flex flex-col">
      <div className="max-w-5xl mx-auto space-y-10 w-full flex-1 flex flex-col">
        <header className="space-y-5 flex-shrink-0">
          <h1 className="text-3xl md:text-5xl font-medium tracking-tight text-white mb-2 font-display">
            Frictionless Core Architecture
          </h1>
          <p className="text-neutral-400 leading-relaxed max-w-3xl text-lg relative pl-4 border-l-2 border-emerald-500/50">
            A cleanly segregated directory tree for the Frictionless Core application, managing multi-tenant encrypted API access, web crawling, vector caching, and LLM automation logic.
          </p>
        </header>

        <div className="flex-1 min-h-[500px]">
          <CodeViewer files={files} />
        </div>
      </div>
    </div>
  );
}
