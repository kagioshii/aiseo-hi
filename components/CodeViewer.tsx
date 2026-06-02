"use client";

import { useState } from "react";
import { Copy, Check, FileCode2 } from "lucide-react";
import { motion, AnimatePresence } from "motion/react";

export default function CodeViewer({ files }: { files: Record<string, string> }) {
  const [activeTab, setActiveTab] = useState(Object.keys(files)[0]);
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(files[activeTab]);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="relative group rounded-xl border border-neutral-800 bg-[#121214] shadow-2xl overflow-hidden flex flex-col min-h-[500px]">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between border-b border-neutral-800/80 bg-[#0A0A0B]">
        <div className="flex overflow-x-auto pb-px scrollbar-none">
          {Object.keys(files).map((filename) => (
            <button
              key={filename}
              onClick={() => setActiveTab(filename)}
              className={`flex items-center gap-2 px-5 py-3.5 text-xs font-mono transition-colors whitespace-nowrap border-b-2 ${
                activeTab === filename
                  ? "border-emerald-500 text-emerald-400 bg-emerald-500/5"
                  : "border-transparent text-neutral-500 hover:text-neutral-300"
              }`}
            >
              <FileCode2 className="w-4 h-4" />
              {filename}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-4 px-5 py-2 sm:py-0 border-t sm:border-t-0 border-neutral-800/80">
          <button
            onClick={handleCopy}
            className="flex items-center gap-2 text-xs font-medium text-neutral-400 hover:text-white transition-colors py-2"
          >
            {copied ? (
              <Check className="w-4 h-4 text-emerald-400" />
            ) : (
              <Copy className="w-4 h-4" />
            )}
            {copied ? "Copied" : "Copy module"}
          </button>
        </div>
      </div>
      <div className="p-5 md:p-8 overflow-x-auto bg-[#121214] relative flex-1">
        <AnimatePresence mode="wait">
          <motion.pre
            key={activeTab}
            initial={{ opacity: 0, y: 5 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -5 }}
            transition={{ duration: 0.15 }}
            className="text-[13px] font-mono leading-relaxed text-neutral-300 m-0"
          >
            <code>{files[activeTab]}</code>
          </motion.pre>
        </AnimatePresence>
      </div>
    </div>
  );
}
