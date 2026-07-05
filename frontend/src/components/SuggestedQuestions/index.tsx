import React from 'react';
import styles from './index.module.less';

interface SuggestedQuestionsProps {
    questions: string[];
    onSelect: (question: string) => void;
    disabled?: boolean;
}

export default function SuggestedQuestions({ questions, onSelect, disabled }: SuggestedQuestionsProps) {
    if (!questions || questions.length === 0) return null;

    return (
        <div className={styles.container}>
            <div className={styles.scrollArea}>
                {questions.map((q, idx) => (
                    <button
                        key={idx}
                        className={styles.questionPill}
                        onClick={() => onSelect(q)}
                        disabled={disabled}
                    >
                        {q}
                    </button>
                ))}
            </div>
        </div>
    );
}
