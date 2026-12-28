import mongoose from 'mongoose';

const resumeSchema = new mongoose.Schema(
  {
    user: { type: mongoose.Schema.Types.ObjectId, ref: 'User', required: true, index: true },
    originalName: String,
    size: Number,
    status: { type: String, enum: ['processing', 'ready', 'failed'], default: 'processing', index: true },
    steps: { type: [String], default: [] },
    error: String,
    ragJobId: String,
    profile: { type: mongoose.Schema.Types.Mixed },
  },
  { timestamps: true },
);

export const Resume = mongoose.model('Resume', resumeSchema);
