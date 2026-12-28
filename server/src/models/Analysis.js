import mongoose from 'mongoose';

const analysisSchema = new mongoose.Schema(
  {
    user: { type: mongoose.Schema.Types.ObjectId, ref: 'User', required: true, index: true },
    resume: { type: mongoose.Schema.Types.ObjectId, ref: 'Resume', index: true },
    resumeName: String,
    company: { type: String, default: 'Generic' },
    role: { type: String, required: true },
    params: { type: mongoose.Schema.Types.Mixed },
    status: { type: String, enum: ['processing', 'ready', 'failed'], default: 'processing', index: true },
    steps: { type: [String], default: [] },
    error: String,
    ragJobId: String,
    result: { type: mongoose.Schema.Types.Mixed },
    // sessionId -> completion time. A map (not an array of objects) keeps updates atomic and portable ($set/$unset on a path)
    completedAt: { type: Map, of: Date, default: () => new Map() },
    chat: {
      type: [new mongoose.Schema({ role: String, content: String, sources: [mongoose.Schema.Types.Mixed], at: { type: Date, default: Date.now } }, { _id: false })],
      default: [],
    },
  },
  { timestamps: true },
);

export const Analysis = mongoose.model('Analysis', analysisSchema);
