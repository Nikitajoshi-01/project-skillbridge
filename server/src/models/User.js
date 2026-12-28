import mongoose from 'mongoose';

const refreshSchema = new mongoose.Schema(
  { tokenHash: String, expiresAt: Date, userAgent: String, createdAt: { type: Date, default: Date.now } },
  { _id: false },
);

const userSchema = new mongoose.Schema(
  {
    name: { type: String, required: true, trim: true, maxlength: 60 },
    email: { type: String, required: true, unique: true, lowercase: true, trim: true },
    passwordHash: { type: String, required: true, select: false },
    refreshTokens: { type: [refreshSchema], default: [], select: false },
    preferences: {
      hoursPerWeek: { type: Number, default: 10 },
      weeks: { type: Number, default: 8 },
    },
  },
  { timestamps: true },
);

userSchema.methods.toPublic = function toPublic() {
  return { id: this._id.toString(), name: this.name, email: this.email, createdAt: this.createdAt, preferences: this.preferences };
};

export const User = mongoose.model('User', userSchema);
