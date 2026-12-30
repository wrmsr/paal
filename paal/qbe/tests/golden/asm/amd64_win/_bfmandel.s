.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $4096, %rsp
	pushq %rsi
	pushq %rdi
	subq $32, %rsp
	movl $4096, %r8d
	xorl %edx, %edx
	leaq -4096(%rbp), %rcx
	callq memset
	subq $-32, %rsp
	addq $13, -4096(%rbp)
Lbb1:
	movq -4096(%rbp), %rax
	testl %eax, %eax
	jz Lbb3
	addq $-1, %rax
	movq %rax, -4096(%rbp)
	addq $2, -4088(%rbp)
	addq $5, -4064(%rbp)
	addq $2, -4056(%rbp)
	addq $1, -4048(%rbp)
	jmp Lbb1
Lbb3:
	addq $6, -4056(%rbp)
	addq $-3, -4048(%rbp)
	leaq -4096(%rbp), %rax
	addq $128, %rax
	addq $15, -3968(%rbp)
Lbb4:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb11
Lbb5:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb7
	addq $72, %rax
	jmp Lbb5
Lbb7:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb8:
	cmpl $0, (%rax)
	jz Lbb10
	addq $-72, %rax
	jmp Lbb8
Lbb10:
	movq %rax, %rcx
	addq $72, %rax
	addq $-1, 72(%rcx)
	jmp Lbb4
Lbb11:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb12:
	cmpl $0, (%rax)
	jz Lbb16
Lbb13:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb15
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb13
Lbb15:
	addq $72, %rax
	jmp Lbb12
Lbb16:
	addq $-72, %rax
Lbb17:
	cmpl $0, (%rax)
	jnz Lbb1806
Lbb18:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb20
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb18
Lbb20:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, 64(%rcx)
	leaq 8(%rcx), %rax
	addq $5, 8(%rcx)
Lbb21:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb26
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 72(%rax), %rcx
Lbb23:
	movq (%rax), %rdx
	testl %edx, %edx
	jz Lbb25
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 72(%rax)
	jmp Lbb23
Lbb25:
	movq %rcx, %rax
	jmp Lbb21
Lbb26:
	addq $1, 56(%rax)
	addq $1, 272(%rax)
	leaq 136(%rax), %rcx
Lbb27:
	cmpl $0, (%rcx)
	jz Lbb29
	addq $-72, %rcx
	jmp Lbb27
Lbb29:
	leaq 24(%rcx), %rax
Lbb30:
	movq 24(%rcx), %rdx
	testl %edx, %edx
	jz Lbb32
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
	jmp Lbb30
Lbb32:
	addq $1, %rdx
	movq %rdx, 24(%rcx)
Lbb33:
	cmpl $0, (%rax)
	jz Lbb1805
	addq $48, %rax
Lbb35:
	cmpl $0, (%rax)
	jz Lbb39
Lbb36:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb38
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb36
Lbb38:
	addq $72, %rax
	jmp Lbb35
Lbb39:
	addq $-72, %rax
Lbb40:
	cmpl $0, (%rax)
	jnz Lbb1804
Lbb41:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb43
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb41
Lbb43:
	xchgq %rax, %rcx
	addq $1, %rax
	movq %rax, 56(%rcx)
	leaq 8(%rcx), %rax
	addq $4, 8(%rcx)
Lbb44:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb49
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 72(%rax), %rcx
Lbb46:
	movq (%rax), %rdx
	testl %edx, %edx
	jz Lbb48
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 72(%rax)
	jmp Lbb46
Lbb48:
	movq %rcx, %rax
	jmp Lbb44
Lbb49:
	addq $1, 48(%rax)
	addq $7, %rcx
	movq %rcx, (%rax)
Lbb50:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb55
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 72(%rax), %rcx
Lbb52:
	movq (%rax), %rdx
	testl %edx, %edx
	jz Lbb54
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 72(%rax)
	jmp Lbb52
Lbb54:
	movq %rcx, %rax
	jmp Lbb50
Lbb55:
	addq $1, 48(%rax)
	subq $80, %rax
Lbb56:
	cmpl $0, (%rax)
	jz Lbb58
	addq $-72, %rax
	jmp Lbb56
Lbb58:
	leaq 24(%rax), %rcx
Lbb59:
	movq (%rcx), %rax
	leaq 48(%rcx), %rsi
	testl %eax, %eax
	jz Lbb1622
Lbb60:
	testl %eax, %eax
	jnz Lbb1621
Lbb61:
	cmpl $0, (%rsi)
	jz Lbb68
	leaq 56(%rsi), %rax
	addq $-48, %rax
Lbb63:
	movq 56(%rsi), %rcx
	testl %ecx, %ecx
	jnz Lbb67
Lbb64:
	movq 8(%rsi), %rcx
	testl %ecx, %ecx
	jz Lbb66
	addq $-1, %rcx
	movq %rcx, 8(%rsi)
	addq $1, 56(%rsi)
	addq $1, 40(%rsi)
	addq $1, 16(%rsi)
	jmp Lbb64
Lbb66:
	leaq 64(%rax), %rsi
	jmp Lbb61
Lbb67:
	addq $-1, %rcx
	movq %rcx, 56(%rsi)
	addq $1, 8(%rsi)
	jmp Lbb63
Lbb68:
	leaq -72(%rsi), %rax
Lbb69:
	cmpl $0, (%rax)
	jz Lbb71
	addq $-72, %rax
	jmp Lbb69
Lbb71:
	addq $72, %rax
Lbb72:
	cmpl $0, (%rax)
	jz Lbb79
	leaq 64(%rax), %rcx
	addq $-56, %rcx
Lbb74:
	movq 64(%rax), %rdx
	testl %edx, %edx
	jnz Lbb78
Lbb75:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb77
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 64(%rax)
	addq $1, 48(%rax)
	addq $1, 24(%rax)
	jmp Lbb75
Lbb77:
	leaq 64(%rcx), %rax
	jmp Lbb72
Lbb78:
	addq $-1, %rdx
	movq %rdx, 64(%rax)
	addq $1, 8(%rax)
	jmp Lbb74
Lbb79:
	addq $-72, %rax
Lbb80:
	cmpl $0, (%rax)
	jz Lbb82
	subq $72, %rax
	jmp Lbb80
Lbb82:
	leaq 56(%rax), %rcx
	addq $-56, %rcx
Lbb83:
	movq 56(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1620
Lbb84:
	movq 0(%rax), %rdx
	testl %edx, %edx
	jz Lbb86
	addq $-1, %rdx
	movq %rdx, 0(%rax)
	addq $1, 56(%rax)
	addq $1, 40(%rax)
	jmp Lbb84
Lbb86:
	xchgq %rcx, %rax
	addq $72, %rax
	addq $15, 72(%rcx)
Lbb87:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb111
Lbb88:
	movq (%rax), %rdx
	movq %rax, %rcx
	addq $72, %rax
	testl %edx, %edx
	jnz Lbb88
	movq %rcx, %rax
	leaq 1(%rdx), %rcx
	movq %rcx, (%rax)
Lbb90:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb110
Lbb91:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb109
Lbb92:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb108
Lbb93:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb107
Lbb94:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb106
Lbb95:
	movq 48(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb105
Lbb96:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb104
Lbb97:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb103
Lbb98:
	movq 72(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb102
Lbb99:
	cmpl $0, (%rax)
	jz Lbb101
	addq $-72, %rax
	jmp Lbb99
Lbb101:
	movq %rax, %rcx
	addq $72, %rax
	addq $-1, 72(%rcx)
	jmp Lbb87
Lbb102:
	addq $-1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb98
Lbb103:
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb97
Lbb104:
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb96
Lbb105:
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb95
Lbb106:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb94
Lbb107:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb93
Lbb108:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb92
Lbb109:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb91
Lbb110:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb90
Lbb111:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb112:
	cmpl $0, (%rax)
	jz Lbb114
	addq $1, 8(%rax)
	addq $72, %rax
	jmp Lbb112
Lbb114:
	addq $-72, %rax
Lbb115:
	cmpl $0, (%rax)
	jz Lbb117
	addq $-72, %rax
	jmp Lbb115
Lbb117:
	leaq 72(%rax), %rcx
Lbb118:
	cmpl $0, (%rcx)
	jz Lbb145
	addq $-1, 8(%rcx)
	leaq 40(%rcx), %rax
	addq $-32, %rax
Lbb120:
	movq 40(%rcx), %rdx
	testl %edx, %edx
	jnz Lbb144
Lbb121:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb133
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 32(%rax)
	subq $8, %rax
Lbb123:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb130
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 16(%rax), %rcx
	addq $-16, %rcx
Lbb125:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jnz Lbb129
Lbb126:
	movq 0(%rax), %rdx
	testl %edx, %edx
	jz Lbb128
	addq $-1, %rdx
	movq %rdx, 0(%rax)
	addq $1, 16(%rax)
	addq $1, 32(%rax)
	jmp Lbb126
Lbb128:
	addq $1, %rdx
	movq %rdx, 0(%rax)
	leaq 72(%rcx), %rax
	jmp Lbb123
Lbb129:
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $1, 0(%rax)
	jmp Lbb125
Lbb130:
	addq $-64, %rax
Lbb131:
	cmpl $0, (%rax)
	jz Lbb121
	addq $-72, %rax
	jmp Lbb131
Lbb133:
	addq $72, %rax
Lbb134:
	cmpl $0, (%rax)
	jz Lbb136
	addq $72, %rax
	jmp Lbb134
Lbb136:
	subq $72, %rax
Lbb137:
	leaq 8(%rax), %rcx
	cmpl $0, (%rax)
	jz Lbb141
Lbb138:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb140
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 80(%rax)
	jmp Lbb138
Lbb140:
	leaq -80(%rcx), %rax
	jmp Lbb137
Lbb141:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb143
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 80(%rax)
	jmp Lbb141
Lbb143:
	addq $1, 0(%rax)
	addq $56, %rcx
	jmp Lbb118
Lbb144:
	addq $-1, %rdx
	movq %rdx, 40(%rcx)
	addq $1, 8(%rcx)
	jmp Lbb120
Lbb145:
	leaq -72(%rcx), %rax
Lbb146:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb161
Lbb147:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb149
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb147
Lbb149:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
Lbb150:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb157
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, -32(%rax)
	leaq -24(%rax), %rcx
	addq $-8, %rcx
Lbb152:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jnz Lbb156
Lbb153:
	movq -32(%rax), %rdx
	testl %edx, %edx
	jz Lbb155
	addq $-1, %rdx
	movq %rdx, -32(%rax)
	addq $1, -24(%rax)
	jmp Lbb153
Lbb155:
	leaq 32(%rcx), %rax
	jmp Lbb150
Lbb156:
	addq $-1, -32(%rax)
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $1, -72(%rax)
	jmp Lbb152
Lbb157:
	leaq -24(%rax), %rcx
Lbb158:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jz Lbb160
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $1, 0(%rax)
	jmp Lbb158
Lbb160:
	addq $1, -32(%rax)
	leaq -80(%rcx), %rax
	jmp Lbb146
Lbb161:
	addq $72, %rax
Lbb162:
	cmpl $0, (%rax)
	jz Lbb164
	addq $1, 8(%rax)
	addq $72, %rax
	jmp Lbb162
Lbb164:
	addq $-72, %rax
Lbb165:
	cmpl $0, (%rax)
	jz Lbb167
	addq $-72, %rax
	jmp Lbb165
Lbb167:
	leaq 72(%rax), %rcx
Lbb168:
	cmpl $0, (%rcx)
	jz Lbb195
	addq $-1, 8(%rcx)
	leaq 48(%rcx), %rax
	addq $-40, %rax
Lbb170:
	movq 48(%rcx), %rdx
	testl %edx, %edx
	jnz Lbb194
Lbb171:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb183
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 40(%rax)
	subq $8, %rax
Lbb173:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb180
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 24(%rax), %rcx
	addq $-24, %rcx
Lbb175:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jnz Lbb179
Lbb176:
	movq 0(%rax), %rdx
	testl %edx, %edx
	jz Lbb178
	addq $-1, %rdx
	movq %rdx, 0(%rax)
	addq $1, 24(%rax)
	addq $1, 32(%rax)
	jmp Lbb176
Lbb178:
	addq $1, %rdx
	movq %rdx, 0(%rax)
	leaq 72(%rcx), %rax
	jmp Lbb173
Lbb179:
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $1, 0(%rax)
	jmp Lbb175
Lbb180:
	addq $-64, %rax
Lbb181:
	cmpl $0, (%rax)
	jz Lbb171
	addq $-72, %rax
	jmp Lbb181
Lbb183:
	addq $72, %rax
Lbb184:
	cmpl $0, (%rax)
	jz Lbb186
	addq $72, %rax
	jmp Lbb184
Lbb186:
	addq $-72, %rax
Lbb187:
	leaq 16(%rax), %rcx
	cmpl $0, (%rax)
	jz Lbb191
Lbb188:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jz Lbb190
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $1, 88(%rax)
	jmp Lbb188
Lbb190:
	leaq -88(%rcx), %rax
	jmp Lbb187
Lbb191:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jz Lbb193
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $1, 88(%rax)
	jmp Lbb191
Lbb193:
	addq $1, 0(%rax)
	addq $48, %rcx
	jmp Lbb168
Lbb194:
	addq $-1, %rdx
	movq %rdx, 48(%rcx)
	addq $1, 8(%rcx)
	jmp Lbb170
Lbb195:
	leaq -72(%rcx), %rax
Lbb196:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb211
Lbb197:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb199
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb197
Lbb199:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
Lbb200:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb207
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, -32(%rax)
	leaq -24(%rax), %rcx
	addq $-8, %rcx
Lbb202:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jnz Lbb206
Lbb203:
	movq -32(%rax), %rdx
	testl %edx, %edx
	jz Lbb205
	addq $-1, %rdx
	movq %rdx, -32(%rax)
	addq $1, -24(%rax)
	jmp Lbb203
Lbb205:
	leaq 32(%rcx), %rax
	jmp Lbb200
Lbb206:
	addq $-1, -32(%rax)
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $1, -72(%rax)
	jmp Lbb202
Lbb207:
	leaq -24(%rax), %rcx
Lbb208:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jz Lbb210
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $1, 0(%rax)
	jmp Lbb208
Lbb210:
	addq $1, -32(%rax)
	leaq -80(%rcx), %rax
	jmp Lbb196
Lbb211:
	addq $72, %rax
Lbb212:
	cmpl $0, (%rax)
	jz Lbb217
	leaq 32(%rax), %rcx
Lbb214:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb216
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $1, -256(%rax)
	jmp Lbb214
Lbb216:
	leaq 40(%rcx), %rax
	jmp Lbb212
Lbb217:
	addq $-72, %rax
Lbb218:
	cmpl $0, (%rax)
	jz Lbb220
	addq $-72, %rax
	jmp Lbb218
Lbb220:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	addq $15, 72(%rcx)
Lbb221:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb228
Lbb222:
	cmpl $0, (%rax)
	jz Lbb224
	addq $72, %rax
	jmp Lbb222
Lbb224:
	addq $-1, -72(%rax)
	subq $144, %rax
Lbb225:
	cmpl $0, (%rax)
	jz Lbb227
	addq $-72, %rax
	jmp Lbb225
Lbb227:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	addq $-1, 72(%rcx)
	jmp Lbb221
Lbb228:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $1, 168(%rax)
	addq $144, %rax
Lbb229:
	cmpl $0, (%rax)
	jz Lbb231
	subq $72, %rax
	jmp Lbb229
Lbb231:
	leaq 72(%rax), %rcx
Lbb232:
	cmpl $0, (%rcx)
	jz Lbb280
	leaq 24(%rcx), %rax
	addq $-24, %rax
Lbb234:
	movq 24(%rcx), %rdx
	testl %edx, %edx
	jz Lbb236
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
	addq $-1, 0(%rcx)
	jmp Lbb234
Lbb236:
	addq $1, %rdx
	movq %rdx, 24(%rcx)
Lbb237:
	movq (%rax), %rdx
	leaq 32(%rax), %rcx
	testl %edx, %edx
	jz Lbb252
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $-1, 24(%rax)
	addq $-32, %rcx
Lbb239:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb241
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $1, 0(%rax)
	jmp Lbb239
Lbb241:
	movq %rcx, %rax
Lbb242:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb237
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 32(%rax)
	subq $72, %rax
Lbb244:
	cmpl $0, (%rax)
	jnz Lbb251
Lbb245:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb247
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb245
Lbb247:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb248:
	cmpl $0, (%rax)
	jz Lbb250
	addq $72, %rax
	jmp Lbb248
Lbb250:
	addq $1, 8(%rax)
	jmp Lbb242
Lbb251:
	subq $72, %rax
	jmp Lbb244
Lbb252:
	addq $1, %rdx
	movq %rdx, (%rax)
	addq $-32, %rcx
Lbb253:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb255
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $-1, 0(%rax)
	jmp Lbb253
Lbb255:
	xchgq %rcx, %rax
	addq $1, %rdx
	movq %rdx, 32(%rcx)
Lbb256:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb273
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 32(%rax)
	leaq 24(%rax), %rcx
	addq $-24, %rcx
Lbb258:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jz Lbb260
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $1, 0(%rax)
	jmp Lbb258
Lbb260:
	movq %rcx, %rax
Lbb261:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb256
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 24(%rax)
	subq $72, %rax
Lbb263:
	cmpl $0, (%rax)
	jnz Lbb272
Lbb264:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb266
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb264
Lbb266:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb267:
	cmpl $0, (%rax)
	jnz Lbb271
Lbb268:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb270
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb268
Lbb270:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb261
Lbb271:
	addq $72, %rax
	jmp Lbb267
Lbb272:
	addq $-72, %rax
	jmp Lbb263
Lbb273:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb274:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb279
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb276:
	cmpl $0, (%rax)
	jz Lbb278
	addq $72, %rax
	jmp Lbb276
Lbb278:
	subq $64, %rax
	jmp Lbb274
Lbb279:
	leaq 64(%rax), %rcx
	jmp Lbb232
Lbb280:
	leaq -72(%rcx), %rax
Lbb281:
	cmpl $0, (%rax)
	jz Lbb283
	addq $-72, %rax
	jmp Lbb281
Lbb283:
	leaq -56(%rax), %rcx
Lbb284:
	movq -56(%rax), %rdx
	testl %edx, %edx
	jz Lbb286
	addq $-1, %rdx
	movq %rdx, -56(%rax)
	addq $1, -48(%rax)
	addq $-1, -24(%rax)
	jmp Lbb284
Lbb286:
	movq 16(%rax), %rdx
	leaq 19(%rdx), %rsi
	movq %rsi, 16(%rax)
	addq $26, %rdx
	movq %rdx, 16(%rax)
	addq $88, %rcx
	addq $-32, %rcx
Lbb287:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb289
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $1, 0(%rax)
	jmp Lbb287
Lbb289:
	leaq 16(%rcx), %rsi
Lbb290:
	movq 0(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1617
Lbb291:
	cmpl $0, (%rsi)
	jz Lbb1398
	addq $1, -56(%rsi)
	leaq -64(%rsi), %rax
Lbb293:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jz Lbb298
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, -8(%rax)
	addq $1, 24(%rax)
Lbb295:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb297
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb295
Lbb297:
	movq %rcx, %rax
	jmp Lbb293
Lbb298:
	movq %rcx, %rax
Lbb299:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb304
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq -16(%rax), %rcx
Lbb301:
	movq -16(%rax), %rdx
	testl %edx, %edx
	jz Lbb303
	addq $-1, %rdx
	movq %rdx, -16(%rax)
	addq $1, -8(%rax)
	addq $-1, 16(%rax)
	jmp Lbb301
Lbb303:
	leaq 24(%rcx), %rax
	jmp Lbb299
Lbb304:
	addq $104, %rax
Lbb305:
	cmpl $0, (%rax)
	jz Lbb313
Lbb306:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb312
Lbb307:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb311
Lbb308:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb310
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb308
Lbb310:
	addq $72, %rax
	jmp Lbb305
Lbb311:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb307
Lbb312:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb306
Lbb313:
	addq $-72, %rax
Lbb314:
	cmpl $0, (%rax)
	jnz Lbb1397
Lbb315:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb317
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb315
Lbb317:
	addq $72, %rax
Lbb318:
	cmpl $0, (%rax)
	jz Lbb325
	leaq 40(%rax), %rcx
	addq $-32, %rcx
Lbb320:
	movq 40(%rax), %rdx
	testl %edx, %edx
	jnz Lbb324
Lbb321:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb323
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 40(%rax)
	addq $1, 16(%rax)
	jmp Lbb321
Lbb323:
	leaq 64(%rcx), %rax
	jmp Lbb318
Lbb324:
	addq $-1, %rdx
	movq %rdx, 40(%rax)
	addq $1, 8(%rax)
	jmp Lbb320
Lbb325:
	addq $-72, %rax
Lbb326:
	cmpl $0, (%rax)
	jz Lbb328
	addq $-72, %rax
	jmp Lbb326
Lbb328:
	addq $72, %rax
Lbb329:
	cmpl $0, (%rax)
	jz Lbb334
	leaq 16(%rax), %rcx
Lbb331:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jz Lbb333
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $1, -56(%rax)
	jmp Lbb331
Lbb333:
	leaq 56(%rcx), %rax
	jmp Lbb329
Lbb334:
	addq $-72, %rax
Lbb335:
	cmpl $0, (%rax)
	jz Lbb337
	addq $-72, %rax
	jmp Lbb335
Lbb337:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	addq $15, 72(%rcx)
Lbb338:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb362
Lbb339:
	movq (%rax), %rdx
	movq %rax, %rcx
	addq $72, %rax
	testl %edx, %edx
	jnz Lbb339
	movq %rcx, %rax
	leaq 1(%rdx), %rcx
	movq %rcx, (%rax)
Lbb341:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb361
Lbb342:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb360
Lbb343:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb359
Lbb344:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb358
Lbb345:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb357
Lbb346:
	movq 48(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb356
Lbb347:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb355
Lbb348:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb354
Lbb349:
	movq 72(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb353
Lbb350:
	cmpl $0, (%rax)
	jz Lbb352
	addq $-72, %rax
	jmp Lbb350
Lbb352:
	movq %rax, %rcx
	addq $72, %rax
	addq $-1, 72(%rcx)
	jmp Lbb338
Lbb353:
	addq $-1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb349
Lbb354:
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb348
Lbb355:
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb347
Lbb356:
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb346
Lbb357:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb345
Lbb358:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb344
Lbb359:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb343
Lbb360:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb342
Lbb361:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb341
Lbb362:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb363:
	cmpl $0, (%rax)
	jz Lbb365
	addq $1, 8(%rax)
	addq $72, %rax
	jmp Lbb363
Lbb365:
	subq $72, %rax
Lbb366:
	cmpl $0, (%rax)
	jz Lbb368
	addq $-72, %rax
	jmp Lbb366
Lbb368:
	leaq 72(%rax), %rcx
Lbb369:
	cmpl $0, (%rcx)
	jz Lbb397
	addq $-1, 8(%rcx)
	leaq 48(%rcx), %rax
	addq $-40, %rax
Lbb371:
	movq 48(%rcx), %rdx
	testl %edx, %edx
	jnz Lbb396
Lbb372:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb385
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 40(%rax)
	subq $8, %rax
Lbb374:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb382
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 16(%rax), %rcx
Lbb376:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jz Lbb378
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $1, 0(%rax)
	jmp Lbb376
Lbb378:
	subq $16, %rcx
Lbb379:
	movq 0(%rax), %rdx
	testl %edx, %edx
	jz Lbb381
	addq $-1, %rdx
	movq %rdx, 0(%rax)
	addq $1, 16(%rax)
	addq $1, 24(%rax)
	jmp Lbb379
Lbb381:
	addq $1, %rdx
	movq %rdx, 0(%rax)
	leaq 72(%rcx), %rax
	jmp Lbb374
Lbb382:
	addq $-64, %rax
Lbb383:
	cmpl $0, (%rax)
	jz Lbb372
	addq $-72, %rax
	jmp Lbb383
Lbb385:
	addq $72, %rax
Lbb386:
	cmpl $0, (%rax)
	jz Lbb388
	addq $72, %rax
	jmp Lbb386
Lbb388:
	addq $-72, %rax
Lbb389:
	leaq 8(%rax), %rcx
	cmpl $0, (%rax)
	jz Lbb393
Lbb390:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb392
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 80(%rax)
	jmp Lbb390
Lbb392:
	leaq -80(%rcx), %rax
	jmp Lbb389
Lbb393:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb395
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 80(%rax)
	jmp Lbb393
Lbb395:
	addq $1, 0(%rax)
	addq $56, %rcx
	jmp Lbb369
Lbb396:
	addq $-1, %rdx
	movq %rdx, 48(%rcx)
	addq $1, 8(%rcx)
	jmp Lbb371
Lbb397:
	leaq -72(%rcx), %rax
Lbb398:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb413
Lbb399:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb401
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb399
Lbb401:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $24, %rax
Lbb402:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb409
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, -24(%rax)
	leaq -16(%rax), %rcx
	addq $-8, %rcx
Lbb404:
	movq -16(%rax), %rdx
	testl %edx, %edx
	jnz Lbb408
Lbb405:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jz Lbb407
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $1, -16(%rax)
	jmp Lbb405
Lbb407:
	leaq 24(%rcx), %rax
	jmp Lbb402
Lbb408:
	addq $-1, -24(%rax)
	addq $-1, %rdx
	movq %rdx, -16(%rax)
	addq $1, -72(%rax)
	jmp Lbb404
Lbb409:
	leaq -16(%rax), %rcx
Lbb410:
	movq -16(%rax), %rdx
	testl %edx, %edx
	jz Lbb412
	addq $-1, %rdx
	movq %rdx, -16(%rax)
	addq $1, 0(%rax)
	jmp Lbb410
Lbb412:
	addq $1, -24(%rax)
	leaq -80(%rcx), %rax
	jmp Lbb398
Lbb413:
	addq $72, %rax
Lbb414:
	cmpl $0, (%rax)
	jz Lbb422
	leaq 48(%rax), %rcx
Lbb416:
	movq 48(%rax), %rdx
	testl %edx, %edx
	jz Lbb418
	addq $-1, %rdx
	movq %rdx, 48(%rax)
	addq $1, 8(%rax)
	jmp Lbb416
Lbb418:
	addq $-40, %rcx
Lbb419:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb421
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 48(%rax)
	addq $1, 16(%rax)
	jmp Lbb419
Lbb421:
	leaq 64(%rcx), %rax
	jmp Lbb414
Lbb422:
	addq $-72, %rax
Lbb423:
	cmpl $0, (%rax)
	jz Lbb425
	addq $-72, %rax
	jmp Lbb423
Lbb425:
	addq $72, %rax
Lbb426:
	cmpl $0, (%rax)
	jz Lbb428
	addq $1, 8(%rax)
	addq $72, %rax
	jmp Lbb426
Lbb428:
	addq $-72, %rax
Lbb429:
	cmpl $0, (%rax)
	jz Lbb431
	addq $-72, %rax
	jmp Lbb429
Lbb431:
	leaq 72(%rax), %rcx
Lbb432:
	cmpl $0, (%rcx)
	jz Lbb459
	addq $-1, 8(%rcx)
	leaq 48(%rcx), %rax
	addq $-40, %rax
Lbb434:
	movq 48(%rcx), %rdx
	testl %edx, %edx
	jnz Lbb458
Lbb435:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb447
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 40(%rax)
	subq $8, %rax
Lbb437:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb444
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 16(%rax), %rcx
	addq $-16, %rcx
Lbb439:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jnz Lbb443
Lbb440:
	movq 0(%rax), %rdx
	testl %edx, %edx
	jz Lbb442
	addq $-1, %rdx
	movq %rdx, 0(%rax)
	addq $1, 16(%rax)
	addq $1, 32(%rax)
	jmp Lbb440
Lbb442:
	addq $1, %rdx
	movq %rdx, 0(%rax)
	leaq 72(%rcx), %rax
	jmp Lbb437
Lbb443:
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $1, 0(%rax)
	jmp Lbb439
Lbb444:
	addq $-64, %rax
Lbb445:
	cmpl $0, (%rax)
	jz Lbb435
	addq $-72, %rax
	jmp Lbb445
Lbb447:
	addq $72, %rax
Lbb448:
	cmpl $0, (%rax)
	jz Lbb450
	addq $72, %rax
	jmp Lbb448
Lbb450:
	addq $-72, %rax
Lbb451:
	leaq 8(%rax), %rcx
	cmpl $0, (%rax)
	jz Lbb455
Lbb452:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb454
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 80(%rax)
	jmp Lbb452
Lbb454:
	leaq -80(%rcx), %rax
	jmp Lbb451
Lbb455:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb457
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 80(%rax)
	jmp Lbb455
Lbb457:
	addq $1, 0(%rax)
	addq $56, %rcx
	jmp Lbb432
Lbb458:
	addq $-1, %rdx
	movq %rdx, 48(%rcx)
	addq $1, 8(%rcx)
	jmp Lbb434
Lbb459:
	leaq -72(%rcx), %rax
Lbb460:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb475
Lbb461:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb463
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb461
Lbb463:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
Lbb464:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb471
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, -32(%rax)
	leaq -24(%rax), %rcx
	addq $-8, %rcx
Lbb466:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jnz Lbb470
Lbb467:
	movq -32(%rax), %rdx
	testl %edx, %edx
	jz Lbb469
	addq $-1, %rdx
	movq %rdx, -32(%rax)
	addq $1, -24(%rax)
	jmp Lbb467
Lbb469:
	leaq 32(%rcx), %rax
	jmp Lbb464
Lbb470:
	addq $-1, -32(%rax)
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $1, -72(%rax)
	jmp Lbb466
Lbb471:
	leaq -24(%rax), %rcx
Lbb472:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jz Lbb474
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $1, 0(%rax)
	jmp Lbb472
Lbb474:
	addq $1, -32(%rax)
	leaq -80(%rcx), %rax
	jmp Lbb460
Lbb475:
	addq $72, %rax
Lbb476:
	cmpl $0, (%rax)
	jz Lbb481
	leaq 32(%rax), %rcx
Lbb478:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb480
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $1, -256(%rax)
	jmp Lbb478
Lbb480:
	leaq 40(%rcx), %rax
	jmp Lbb476
Lbb481:
	addq $-72, %rax
Lbb482:
	cmpl $0, (%rax)
	jz Lbb484
	addq $-72, %rax
	jmp Lbb482
Lbb484:
	addq $72, %rax
Lbb485:
	cmpl $0, (%rax)
	jz Lbb490
	leaq 24(%rax), %rcx
Lbb487:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jz Lbb489
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $1, -264(%rax)
	jmp Lbb487
Lbb489:
	leaq 48(%rcx), %rax
	jmp Lbb485
Lbb490:
	addq $-72, %rax
Lbb491:
	cmpl $0, (%rax)
	jz Lbb493
	addq $-72, %rax
	jmp Lbb491
Lbb493:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	movq 72(%rcx), %rdx
	leaq 8(%rdx), %rsi
	movq %rsi, 72(%rcx)
	addq $15, %rdx
	movq %rdx, 72(%rcx)
Lbb494:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb501
Lbb495:
	cmpl $0, (%rax)
	jz Lbb497
	addq $72, %rax
	jmp Lbb495
Lbb497:
	addq $-1, -72(%rax)
	subq $144, %rax
Lbb498:
	cmpl $0, (%rax)
	jz Lbb500
	addq $-72, %rax
	jmp Lbb498
Lbb500:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	addq $-1, 72(%rcx)
	jmp Lbb494
Lbb501:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb502:
	cmpl $0, (%rax)
	jz Lbb509
	leaq 64(%rax), %rcx
	addq $-56, %rcx
Lbb504:
	movq 64(%rax), %rdx
	testl %edx, %edx
	jnz Lbb508
Lbb505:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb507
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 64(%rax)
	addq $1, 16(%rax)
	jmp Lbb505
Lbb507:
	leaq 64(%rcx), %rax
	jmp Lbb502
Lbb508:
	addq $-1, %rdx
	movq %rdx, 64(%rax)
	addq $1, 8(%rax)
	jmp Lbb504
Lbb509:
	addq $-72, %rax
Lbb510:
	cmpl $0, (%rax)
	jz Lbb512
	addq $-72, %rax
	jmp Lbb510
Lbb512:
	addq $72, %rax
Lbb513:
	cmpl $0, (%rax)
	jz Lbb517
Lbb514:
	movq 48(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb516
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb514
Lbb516:
	addq $72, %rax
	jmp Lbb513
Lbb517:
	addq $-72, %rax
Lbb518:
	cmpl $0, (%rax)
	jz Lbb520
	addq $-72, %rax
	jmp Lbb518
Lbb520:
	addq $1, 32(%rax)
	leaq 40(%rax), %rcx
Lbb521:
	movq 40(%rax), %rdx
	testl %edx, %edx
	jz Lbb523
	addq $-1, %rdx
	movq %rdx, 40(%rax)
	addq $-1, 32(%rax)
	addq $1, 0(%rax)
	jmp Lbb521
Lbb523:
	leaq 8(%rcx), %rax
Lbb524:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb531
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq -48(%rax), %rcx
	addq $40, %rcx
Lbb526:
	movq -48(%rax), %rdx
	testl %edx, %edx
	jnz Lbb530
Lbb527:
	movq -8(%rax), %rdx
	testl %edx, %edx
	jz Lbb529
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $1, -48(%rax)
	jmp Lbb527
Lbb529:
	addq $-1, -16(%rax)
	addq $1, %rdx
	movq %rdx, -8(%rax)
	leaq 8(%rcx), %rax
	jmp Lbb524
Lbb530:
	addq $-1, %rdx
	movq %rdx, -48(%rax)
	addq $1, -8(%rax)
	addq $2, -16(%rax)
	jmp Lbb526
Lbb531:
	leaq -8(%rax), %rcx
Lbb532:
	movq -8(%rax), %rdx
	testl %edx, %edx
	jz Lbb534
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $1, 0(%rax)
	jmp Lbb532
Lbb534:
	leaq -40(%rcx), %rdx
Lbb535:
	movq -48(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1396
Lbb536:
	movq 0(%rax), %rsi
	testl %esi, %esi
	jz Lbb538
	addq $-1, %rsi
	movq %rsi, 0(%rax)
	jmp Lbb536
Lbb538:
	addq $1, %rcx
	movq %rcx, -48(%rax)
	leaq 32(%rdx), %rcx
	addq $-32, %rcx
Lbb539:
	movq -16(%rax), %rdx
	testl %edx, %edx
	jz Lbb541
	addq $-1, %rdx
	movq %rdx, -16(%rax)
	addq $-1, -48(%rax)
	jmp Lbb539
Lbb541:
	xchgq %rcx, %rax
	addq $1, %rdx
	movq %rdx, -16(%rcx)
Lbb542:
	movq (%rax), %rcx
	leaq 32(%rax), %rdx
	testl %ecx, %ecx
	jz Lbb667
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 32(%rax)
	leaq 72(%rax), %rcx
Lbb544:
	cmpl $0, (%rcx)
	jz Lbb592
	leaq 16(%rcx), %rax
	addq $-16, %rax
Lbb546:
	movq 16(%rcx), %rdx
	testl %edx, %edx
	jz Lbb548
	addq $-1, %rdx
	movq %rdx, 16(%rcx)
	addq $-1, 0(%rcx)
	jmp Lbb546
Lbb548:
	addq $1, %rdx
	movq %rdx, 16(%rcx)
Lbb549:
	movq (%rax), %rdx
	leaq 24(%rax), %rcx
	testl %edx, %edx
	jz Lbb564
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $-1, 16(%rax)
	addq $-24, %rcx
Lbb551:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jz Lbb553
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $1, 0(%rax)
	jmp Lbb551
Lbb553:
	movq %rcx, %rax
Lbb554:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb549
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 24(%rax)
	subq $72, %rax
Lbb556:
	cmpl $0, (%rax)
	jnz Lbb563
Lbb557:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb559
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb557
Lbb559:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb560:
	cmpl $0, (%rax)
	jz Lbb562
	addq $72, %rax
	jmp Lbb560
Lbb562:
	addq $1, 8(%rax)
	jmp Lbb554
Lbb563:
	addq $-72, %rax
	jmp Lbb556
Lbb564:
	addq $1, %rdx
	movq %rdx, (%rax)
	addq $-24, %rcx
Lbb565:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jz Lbb567
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $-1, 0(%rax)
	jmp Lbb565
Lbb567:
	xchgq %rcx, %rax
	addq $1, %rdx
	movq %rdx, 24(%rcx)
Lbb568:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb585
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 24(%rax)
	leaq 16(%rax), %rcx
	addq $-16, %rcx
Lbb570:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jz Lbb572
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $1, 0(%rax)
	jmp Lbb570
Lbb572:
	movq %rcx, %rax
Lbb573:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb568
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 16(%rax)
	subq $72, %rax
Lbb575:
	cmpl $0, (%rax)
	jnz Lbb584
Lbb576:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb578
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb576
Lbb578:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb579:
	cmpl $0, (%rax)
	jnz Lbb583
Lbb580:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb582
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb580
Lbb582:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb573
Lbb583:
	addq $72, %rax
	jmp Lbb579
Lbb584:
	subq $72, %rax
	jmp Lbb575
Lbb585:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb586:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb591
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb588:
	cmpl $0, (%rax)
	jz Lbb590
	addq $72, %rax
	jmp Lbb588
Lbb590:
	addq $-64, %rax
	jmp Lbb586
Lbb591:
	leaq 64(%rax), %rcx
	jmp Lbb544
Lbb592:
	addq $-72, %rcx
Lbb593:
	cmpl $0, (%rcx)
	jz Lbb595
	addq $-72, %rcx
	jmp Lbb593
Lbb595:
	leaq 32(%rcx), %rax
	addq $-32, %rax
Lbb596:
	movq 32(%rcx), %rdx
	testl %edx, %edx
	jnz Lbb666
Lbb597:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb629
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 32(%rax)
	addq $72, %rax
Lbb599:
	cmpl $0, (%rax)
	jz Lbb606
	addq $1, 8(%rax)
	leaq 24(%rax), %rcx
	addq $-16, %rcx
Lbb601:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jnz Lbb605
Lbb602:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb604
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 24(%rax)
	jmp Lbb602
Lbb604:
	leaq 64(%rcx), %rax
	jmp Lbb599
Lbb605:
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $-1, 8(%rax)
	jmp Lbb601
Lbb606:
	addq $1, -64(%rax)
	subq $72, %rax
Lbb607:
	cmpl $0, (%rax)
	jnz Lbb610
Lbb608:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb597
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb608
Lbb610:
	leaq 8(%rax), %rcx
Lbb611:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz Lbb620
Lbb612:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz Lbb616
Lbb613:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb615
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 32(%rax)
	jmp Lbb613
Lbb615:
	leaq -96(%rcx), %rax
	jmp Lbb607
Lbb616:
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 32(%rax)
Lbb617:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb619
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $-1, 32(%rax)
	addq $1, -80(%rax)
	jmp Lbb617
Lbb619:
	leaq -8(%rcx), %rax
	jmp Lbb612
Lbb620:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	addq $1, 40(%rcx)
Lbb621:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz Lbb625
Lbb622:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb624
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $-1, 32(%rax)
	addq $1, -80(%rax)
	jmp Lbb622
Lbb624:
	leaq -16(%rcx), %rax
	movq %rax, %rcx
	jmp Lbb611
Lbb625:
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $-1, 32(%rax)
	addq $1, -80(%rax)
Lbb626:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jnz Lbb628
	leaq -8(%rcx), %rax
	jmp Lbb621
Lbb628:
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 32(%rax)
	jmp Lbb626
Lbb629:
	leaq 24(%rax), %rcx
	addq $-24, %rcx
Lbb630:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jz Lbb632
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $1, 0(%rax)
	jmp Lbb630
Lbb632:
	movq %rcx, %rax
Lbb633:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb542
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 24(%rax)
	addq $72, %rax
Lbb635:
	cmpl $0, (%rax)
	jz Lbb642
	addq $1, 8(%rax)
	leaq 16(%rax), %rcx
	addq $-8, %rcx
Lbb637:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jnz Lbb641
Lbb638:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb640
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 16(%rax)
	jmp Lbb638
Lbb640:
	leaq 64(%rcx), %rax
	jmp Lbb635
Lbb641:
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $-1, 8(%rax)
	jmp Lbb637
Lbb642:
	addq $1, -64(%rax)
	subq $72, %rax
Lbb643:
	cmpl $0, (%rax)
	jz Lbb665
	leaq 8(%rax), %rcx
Lbb645:
	movq (%rcx), %rdx
	leaq 16(%rcx), %rax
	testl %edx, %edx
	jnz Lbb655
Lbb646:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb651
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 24(%rax)
	leaq -8(%rax), %rcx
Lbb648:
	movq -8(%rax), %rdx
	testl %edx, %edx
	jz Lbb650
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, 24(%rax)
	addq $1, -88(%rax)
	jmp Lbb648
Lbb650:
	leaq 8(%rcx), %rax
	jmp Lbb646
Lbb651:
	leaq -8(%rax), %rcx
Lbb652:
	movq -8(%rax), %rdx
	testl %edx, %edx
	jz Lbb654
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $1, 24(%rax)
	jmp Lbb652
Lbb654:
	leaq -88(%rcx), %rax
	jmp Lbb643
Lbb655:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	addq $1, 40(%rcx)
Lbb656:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb661
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 24(%rax)
	addq $1, -88(%rax)
Lbb658:
	leaq -8(%rax), %rdx
	movq -8(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb660
	movq %rdx, %rax
	addq $8, %rax
	jmp Lbb656
Lbb660:
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	addq $1, 24(%rax)
	jmp Lbb658
Lbb661:
	leaq -8(%rax), %rcx
Lbb662:
	movq -8(%rax), %rdx
	testl %edx, %edx
	jz Lbb664
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, 24(%rax)
	addq $1, -88(%rax)
	jmp Lbb662
Lbb664:
	leaq -8(%rcx), %rax
	movq %rax, %rcx
	jmp Lbb645
Lbb665:
	addq $1, 48(%rax)
	jmp Lbb633
Lbb666:
	addq $-1, %rdx
	movq %rdx, 32(%rcx)
	addq $1, 0(%rcx)
	jmp Lbb596
Lbb667:
	leaq -32(%rdx), %rcx
Lbb668:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1395
Lbb669:
	movq (%rcx), %rdx
	leaq 72(%rcx), %rax
	testl %edx, %edx
	jz Lbb695
	addq $-1, %rdx
	movq %rdx, (%rcx)
	addq $1, 32(%rcx)
Lbb671:
	cmpl $0, (%rax)
	jz Lbb673
	addq $72, %rax
	jmp Lbb671
Lbb673:
	addq $-72, %rax
Lbb674:
	cmpl $0, (%rax)
	jz Lbb694
	leaq 8(%rax), %rcx
Lbb676:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz Lbb685
Lbb677:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz Lbb681
Lbb678:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb680
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 32(%rax)
	jmp Lbb678
Lbb680:
	leaq -96(%rcx), %rax
	jmp Lbb674
Lbb681:
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 32(%rax)
Lbb682:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb684
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $-1, 32(%rax)
	addq $1, -80(%rax)
	jmp Lbb682
Lbb684:
	leaq -8(%rcx), %rax
	jmp Lbb677
Lbb685:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	addq $1, 40(%rcx)
Lbb686:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz Lbb690
Lbb687:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb689
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $-1, 32(%rax)
	addq $1, -80(%rax)
	jmp Lbb687
Lbb689:
	leaq -16(%rcx), %rax
	movq %rax, %rcx
	jmp Lbb676
Lbb690:
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $-1, 32(%rax)
	addq $1, -80(%rax)
Lbb691:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb693
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 32(%rax)
	jmp Lbb691
Lbb693:
	leaq -8(%rcx), %rax
	jmp Lbb686
Lbb694:
	movq %rax, %rcx
	jmp Lbb669
Lbb695:
	xchgq %rax, %rcx
Lbb696:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1394
Lbb697:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1393
Lbb698:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb700
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	jmp Lbb698
Lbb700:
	movq %rcx, %rax
Lbb701:
	cmpl $0, (%rax)
	jz Lbb707
Lbb702:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb706
Lbb703:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb705
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb703
Lbb705:
	addq $72, %rax
	jmp Lbb701
Lbb706:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb702
Lbb707:
	addq $-72, %rax
Lbb708:
	cmpl $0, (%rax)
	jz Lbb710
	addq $-72, %rax
	jmp Lbb708
Lbb710:
	addq $72, %rax
Lbb711:
	cmpl $0, (%rax)
	jz Lbb719
	leaq 40(%rax), %rcx
Lbb713:
	movq 40(%rax), %rdx
	testl %edx, %edx
	jz Lbb715
	addq $-1, %rdx
	movq %rdx, 40(%rax)
	addq $1, 8(%rax)
	jmp Lbb713
Lbb715:
	addq $-32, %rcx
Lbb716:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb718
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 40(%rax)
	addq $1, 16(%rax)
	jmp Lbb716
Lbb718:
	leaq 64(%rcx), %rax
	jmp Lbb711
Lbb719:
	addq $-72, %rax
Lbb720:
	cmpl $0, (%rax)
	jz Lbb722
	addq $-72, %rax
	jmp Lbb720
Lbb722:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	addq $15, 72(%rcx)
Lbb723:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb747
Lbb724:
	movq (%rax), %rdx
	movq %rax, %rcx
	addq $72, %rax
	testl %edx, %edx
	jnz Lbb724
	movq %rcx, %rax
	leaq 1(%rdx), %rcx
	movq %rcx, (%rax)
Lbb726:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb746
Lbb727:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb745
Lbb728:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb744
Lbb729:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb743
Lbb730:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb742
Lbb731:
	movq 48(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb741
Lbb732:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb740
Lbb733:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb739
Lbb734:
	movq 72(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb738
Lbb735:
	cmpl $0, (%rax)
	jz Lbb737
	addq $-72, %rax
	jmp Lbb735
Lbb737:
	movq %rax, %rcx
	addq $72, %rax
	addq $-1, 72(%rcx)
	jmp Lbb723
Lbb738:
	addq $-1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb734
Lbb739:
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb733
Lbb740:
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb732
Lbb741:
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb731
Lbb742:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb730
Lbb743:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb729
Lbb744:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb728
Lbb745:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb727
Lbb746:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb726
Lbb747:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb748:
	cmpl $0, (%rax)
	jz Lbb750
	addq $1, 8(%rax)
	addq $72, %rax
	jmp Lbb748
Lbb750:
	addq $-72, %rax
Lbb751:
	cmpl $0, (%rax)
	jz Lbb753
	addq $-72, %rax
	jmp Lbb751
Lbb753:
	leaq 72(%rax), %rcx
Lbb754:
	cmpl $0, (%rcx)
	jz Lbb781
	addq $-1, 8(%rcx)
	leaq 40(%rcx), %rax
	addq $-32, %rax
Lbb756:
	movq 40(%rcx), %rdx
	testl %edx, %edx
	jnz Lbb780
Lbb757:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb769
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 32(%rax)
	subq $8, %rax
Lbb759:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb766
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 16(%rax), %rcx
	addq $-16, %rcx
Lbb761:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jnz Lbb765
Lbb762:
	movq 0(%rax), %rdx
	testl %edx, %edx
	jz Lbb764
	addq $-1, %rdx
	movq %rdx, 0(%rax)
	addq $1, 16(%rax)
	addq $1, 24(%rax)
	jmp Lbb762
Lbb764:
	addq $1, %rdx
	movq %rdx, 0(%rax)
	leaq 72(%rcx), %rax
	jmp Lbb759
Lbb765:
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $1, 0(%rax)
	jmp Lbb761
Lbb766:
	addq $-64, %rax
Lbb767:
	cmpl $0, (%rax)
	jz Lbb757
	addq $-72, %rax
	jmp Lbb767
Lbb769:
	addq $72, %rax
Lbb770:
	cmpl $0, (%rax)
	jz Lbb772
	addq $72, %rax
	jmp Lbb770
Lbb772:
	subq $72, %rax
Lbb773:
	leaq 8(%rax), %rcx
	cmpl $0, (%rax)
	jz Lbb777
Lbb774:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb776
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 80(%rax)
	jmp Lbb774
Lbb776:
	leaq -80(%rcx), %rax
	jmp Lbb773
Lbb777:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb779
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 80(%rax)
	jmp Lbb777
Lbb779:
	addq $1, 0(%rax)
	addq $56, %rcx
	jmp Lbb754
Lbb780:
	addq $-1, %rdx
	movq %rdx, 40(%rcx)
	addq $1, 8(%rcx)
	jmp Lbb756
Lbb781:
	leaq -72(%rcx), %rax
Lbb782:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb797
Lbb783:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb785
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb783
Lbb785:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $24, %rax
Lbb786:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb793
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, -24(%rax)
	leaq -16(%rax), %rcx
	addq $-8, %rcx
Lbb788:
	movq -16(%rax), %rdx
	testl %edx, %edx
	jnz Lbb792
Lbb789:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jz Lbb791
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $1, -16(%rax)
	jmp Lbb789
Lbb791:
	leaq 24(%rcx), %rax
	jmp Lbb786
Lbb792:
	addq $-1, -24(%rax)
	addq $-1, %rdx
	movq %rdx, -16(%rax)
	addq $1, -72(%rax)
	jmp Lbb788
Lbb793:
	leaq -16(%rax), %rcx
Lbb794:
	movq -16(%rax), %rdx
	testl %edx, %edx
	jz Lbb796
	addq $-1, %rdx
	movq %rdx, -16(%rax)
	addq $1, 0(%rax)
	jmp Lbb794
Lbb796:
	addq $1, -24(%rax)
	leaq -80(%rcx), %rax
	jmp Lbb782
Lbb797:
	addq $72, %rax
Lbb798:
	cmpl $0, (%rax)
	jz Lbb803
	leaq 24(%rax), %rcx
Lbb800:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jz Lbb802
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $1, -264(%rax)
	jmp Lbb800
Lbb802:
	leaq 48(%rcx), %rax
	jmp Lbb798
Lbb803:
	addq $-72, %rax
Lbb804:
	cmpl $0, (%rax)
	jnz Lbb1392
Lbb805:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb807
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb805
Lbb807:
	leaq 72(%rax), %rcx
	addq $15, 72(%rax)
Lbb808:
	movq (%rcx), %rax
	testl %eax, %eax
	jz Lbb815
Lbb809:
	cmpl $0, (%rcx)
	jz Lbb811
	addq $72, %rcx
	jmp Lbb809
Lbb811:
	addq $-1, -72(%rcx)
	leaq -144(%rcx), %rax
Lbb812:
	cmpl $0, (%rax)
	jz Lbb814
	addq $-72, %rax
	jmp Lbb812
Lbb814:
	leaq 72(%rax), %rcx
	addq $-1, 72(%rax)
	jmp Lbb808
Lbb815:
	addq $1, %rax
	movq %rax, (%rcx)
Lbb816:
	cmpl $0, (%rcx)
	jz Lbb864
	leaq 24(%rcx), %rax
	addq $-24, %rax
Lbb818:
	movq 24(%rcx), %rdx
	testl %edx, %edx
	jz Lbb820
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
	addq $-1, 0(%rcx)
	jmp Lbb818
Lbb820:
	addq $1, %rdx
	movq %rdx, 24(%rcx)
Lbb821:
	movq (%rax), %rdx
	leaq 32(%rax), %rcx
	testl %edx, %edx
	jz Lbb836
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $-1, 24(%rax)
	addq $-32, %rcx
Lbb823:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb825
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $1, 0(%rax)
	jmp Lbb823
Lbb825:
	movq %rcx, %rax
Lbb826:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb821
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 32(%rax)
	subq $72, %rax
Lbb828:
	cmpl $0, (%rax)
	jnz Lbb835
Lbb829:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb831
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb829
Lbb831:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb832:
	cmpl $0, (%rax)
	jz Lbb834
	addq $72, %rax
	jmp Lbb832
Lbb834:
	addq $1, 8(%rax)
	jmp Lbb826
Lbb835:
	addq $-72, %rax
	jmp Lbb828
Lbb836:
	addq $1, %rdx
	movq %rdx, (%rax)
	addq $-32, %rcx
Lbb837:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb839
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $-1, 0(%rax)
	jmp Lbb837
Lbb839:
	xchgq %rcx, %rax
	addq $1, %rdx
	movq %rdx, 32(%rcx)
Lbb840:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb857
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 32(%rax)
	leaq 24(%rax), %rcx
	addq $-24, %rcx
Lbb842:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jz Lbb844
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $1, 0(%rax)
	jmp Lbb842
Lbb844:
	movq %rcx, %rax
Lbb845:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb840
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 24(%rax)
	subq $72, %rax
Lbb847:
	cmpl $0, (%rax)
	jnz Lbb856
Lbb848:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb850
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb848
Lbb850:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb851:
	cmpl $0, (%rax)
	jnz Lbb855
Lbb852:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb854
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb852
Lbb854:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb845
Lbb855:
	addq $72, %rax
	jmp Lbb851
Lbb856:
	addq $-72, %rax
	jmp Lbb847
Lbb857:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb858:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb863
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb860:
	cmpl $0, (%rax)
	jz Lbb862
	addq $72, %rax
	jmp Lbb860
Lbb862:
	addq $-64, %rax
	jmp Lbb858
Lbb863:
	leaq 64(%rax), %rcx
	jmp Lbb816
Lbb864:
	addq $-72, %rcx
Lbb865:
	cmpl $0, (%rcx)
	jz Lbb867
	addq $-72, %rcx
	jmp Lbb865
Lbb867:
	leaq 24(%rcx), %rax
	addq $-24, %rax
Lbb868:
	movq 24(%rcx), %rdx
	testl %edx, %edx
	jnz Lbb1391
Lbb869:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb899
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 24(%rax)
	addq $72, %rax
Lbb871:
	cmpl $0, (%rax)
	jz Lbb878
	addq $1, 8(%rax)
	leaq 32(%rax), %rcx
	addq $-24, %rcx
Lbb873:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jnz Lbb877
Lbb874:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb876
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 32(%rax)
	jmp Lbb874
Lbb876:
	leaq 64(%rcx), %rax
	jmp Lbb871
Lbb877:
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $-1, 8(%rax)
	jmp Lbb873
Lbb878:
	addq $1, -64(%rax)
	subq $72, %rax
Lbb879:
	cmpl $0, (%rax)
	jz Lbb869
	leaq 8(%rax), %rcx
Lbb881:
	movq (%rcx), %rdx
	leaq 16(%rcx), %rax
	testl %edx, %edx
	jnz Lbb890
Lbb882:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz Lbb886
Lbb883:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb885
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, -8(%rax)
	jmp Lbb883
Lbb885:
	leaq -104(%rcx), %rax
	jmp Lbb879
Lbb886:
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, -8(%rax)
Lbb887:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb889
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $-1, -8(%rax)
	addq $1, -88(%rax)
	jmp Lbb887
Lbb889:
	leaq -8(%rcx), %rax
	jmp Lbb882
Lbb890:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	addq $1, 8(%rcx)
Lbb891:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz Lbb895
Lbb892:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb894
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $-1, -8(%rax)
	addq $1, -88(%rax)
	jmp Lbb892
Lbb894:
	leaq -24(%rcx), %rax
	movq %rax, %rcx
	jmp Lbb881
Lbb895:
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $-1, -8(%rax)
	addq $1, -88(%rax)
Lbb896:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb898
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, -8(%rax)
	jmp Lbb896
Lbb898:
	leaq -8(%rcx), %rax
	jmp Lbb891
Lbb899:
	leaq 32(%rax), %rcx
	addq $-32, %rcx
Lbb900:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1390
Lbb901:
	movq (%rcx), %rdx
	leaq 72(%rcx), %rax
	testl %edx, %edx
	jnz Lbb1358
Lbb902:
	cmpl $0, (%rax)
	jz Lbb910
Lbb903:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb909
Lbb904:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb908
Lbb905:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb907
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb905
Lbb907:
	addq $72, %rax
	jmp Lbb902
Lbb908:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb904
Lbb909:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb903
Lbb910:
	addq $-72, %rax
Lbb911:
	cmpl $0, (%rax)
	jnz Lbb1357
Lbb912:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1356
Lbb913:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb915
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb913
Lbb915:
	addq $72, %rax
Lbb916:
	cmpl $0, (%rax)
	jz Lbb924
	leaq 56(%rax), %rcx
Lbb918:
	movq 56(%rax), %rdx
	testl %edx, %edx
	jz Lbb920
	addq $-1, %rdx
	movq %rdx, 56(%rax)
	addq $1, 8(%rax)
	jmp Lbb918
Lbb920:
	addq $-48, %rcx
Lbb921:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb923
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 56(%rax)
	addq $1, 24(%rax)
	jmp Lbb921
Lbb923:
	leaq 64(%rcx), %rax
	jmp Lbb916
Lbb924:
	addq $-72, %rax
Lbb925:
	cmpl $0, (%rax)
	jz Lbb927
	addq $-72, %rax
	jmp Lbb925
Lbb927:
	addq $1, 32(%rax)
	leaq 40(%rax), %rcx
Lbb928:
	movq 40(%rax), %rdx
	testl %edx, %edx
	jz Lbb930
	addq $-1, %rdx
	movq %rdx, 40(%rax)
	addq $-1, 32(%rax)
	addq $1, 0(%rax)
	jmp Lbb928
Lbb930:
	leaq 16(%rcx), %rax
Lbb931:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb938
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq -56(%rax), %rcx
	addq $40, %rcx
Lbb933:
	movq -56(%rax), %rdx
	testl %edx, %edx
	jnz Lbb937
Lbb934:
	movq -16(%rax), %rdx
	testl %edx, %edx
	jz Lbb936
	addq $-1, %rdx
	movq %rdx, -16(%rax)
	addq $1, -56(%rax)
	jmp Lbb934
Lbb936:
	addq $-1, -24(%rax)
	addq $1, %rdx
	movq %rdx, -16(%rax)
	leaq 16(%rcx), %rax
	jmp Lbb931
Lbb937:
	addq $-1, %rdx
	movq %rdx, -56(%rax)
	addq $1, -16(%rax)
	addq $2, -24(%rax)
	jmp Lbb933
Lbb938:
	leaq -16(%rax), %rcx
Lbb939:
	movq -16(%rax), %rdx
	testl %edx, %edx
	jz Lbb941
	addq $-1, %rdx
	movq %rdx, -16(%rax)
	addq $1, 0(%rax)
	jmp Lbb939
Lbb941:
	addq $-40, %rcx
Lbb942:
	movq -56(%rax), %rdx
	testl %edx, %edx
	jz Lbb944
	addq $-1, %rdx
	movq %rdx, -56(%rax)
	addq $1, -16(%rax)
	jmp Lbb942
Lbb944:
	addq $1, %rdx
	movq %rdx, -56(%rax)
	addq $32, %rcx
	addq $-32, %rcx
Lbb945:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jz Lbb947
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $-1, -56(%rax)
	jmp Lbb945
Lbb947:
	xchgq %rcx, %rax
	addq $1, %rdx
	movq %rdx, -24(%rcx)
Lbb948:
	movq (%rax), %rcx
	leaq 32(%rax), %rdx
	testl %ecx, %ecx
	jz Lbb1078
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 32(%rax)
	leaq 72(%rax), %rcx
Lbb950:
	cmpl $0, (%rcx)
	jz Lbb998
	leaq 24(%rcx), %rax
	addq $-24, %rax
Lbb952:
	movq 24(%rcx), %rdx
	testl %edx, %edx
	jz Lbb954
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
	addq $-1, 0(%rcx)
	jmp Lbb952
Lbb954:
	addq $1, %rdx
	movq %rdx, 24(%rcx)
Lbb955:
	movq (%rax), %rdx
	leaq 16(%rax), %rcx
	testl %edx, %edx
	jz Lbb970
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $-1, 24(%rax)
	addq $-16, %rcx
Lbb957:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jz Lbb959
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $1, 0(%rax)
	jmp Lbb957
Lbb959:
	movq %rcx, %rax
Lbb960:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb955
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 16(%rax)
	addq $-72, %rax
Lbb962:
	cmpl $0, (%rax)
	jnz Lbb969
Lbb963:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb965
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb963
Lbb965:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb966:
	cmpl $0, (%rax)
	jz Lbb968
	addq $72, %rax
	jmp Lbb966
Lbb968:
	addq $1, 8(%rax)
	jmp Lbb960
Lbb969:
	addq $-72, %rax
	jmp Lbb962
Lbb970:
	addq $1, %rdx
	movq %rdx, (%rax)
	addq $-16, %rcx
Lbb971:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jz Lbb973
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $-1, 0(%rax)
	jmp Lbb971
Lbb973:
	xchgq %rcx, %rax
	addq $1, %rdx
	movq %rdx, 16(%rcx)
Lbb974:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb991
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 16(%rax)
	leaq 24(%rax), %rcx
Lbb976:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jz Lbb978
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $1, 0(%rax)
	jmp Lbb976
Lbb978:
	leaq -24(%rcx), %rax
Lbb979:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb974
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 24(%rax)
	subq $72, %rax
Lbb981:
	cmpl $0, (%rax)
	jnz Lbb990
Lbb982:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb984
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb982
Lbb984:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb985:
	cmpl $0, (%rax)
	jnz Lbb989
Lbb986:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb988
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb986
Lbb988:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb979
Lbb989:
	addq $72, %rax
	jmp Lbb985
Lbb990:
	addq $-72, %rax
	jmp Lbb981
Lbb991:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb992:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb997
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb994:
	cmpl $0, (%rax)
	jz Lbb996
	addq $72, %rax
	jmp Lbb994
Lbb996:
	subq $64, %rax
	jmp Lbb992
Lbb997:
	leaq 64(%rax), %rcx
	jmp Lbb950
Lbb998:
	leaq -72(%rcx), %rax
Lbb999:
	cmpl $0, (%rax)
	jz Lbb1001
	addq $-72, %rax
	jmp Lbb999
Lbb1001:
	leaq 24(%rax), %rcx
	addq $-24, %rcx
Lbb1002:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1077
Lbb1003:
	movq (%rcx), %rax
	testl %eax, %eax
	jz Lbb1042
	addq $-1, %rax
	movq %rax, (%rcx)
	addq $1, 24(%rcx)
	leaq 72(%rcx), %rax
Lbb1005:
	cmpl $0, (%rax)
	jz Lbb1012
	addq $1, 8(%rax)
	leaq 16(%rax), %rcx
	addq $-8, %rcx
Lbb1007:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1011
Lbb1008:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1010
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 16(%rax)
	jmp Lbb1008
Lbb1010:
	leaq 64(%rcx), %rax
	jmp Lbb1005
Lbb1011:
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $-1, 8(%rax)
	jmp Lbb1007
Lbb1012:
	addq $1, -64(%rax)
	subq $72, %rax
Lbb1013:
	cmpl $0, (%rax)
	jnz Lbb1021
Lbb1014:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1016
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1014
Lbb1016:
	leaq 56(%rax), %rcx
	addq $-56, %rcx
Lbb1017:
	movq 56(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1020
Lbb1018:
	movq 0(%rax), %rdx
	testl %edx, %edx
	jz Lbb1003
	addq $-1, %rdx
	movq %rdx, 0(%rax)
	addq $1, 56(%rax)
	addq $1, 40(%rax)
	jmp Lbb1018
Lbb1020:
	addq $-1, %rdx
	movq %rdx, 56(%rax)
	addq $1, 0(%rax)
	jmp Lbb1017
Lbb1021:
	leaq 8(%rax), %rcx
Lbb1022:
	movq (%rcx), %rdx
	leaq 16(%rcx), %rax
	testl %edx, %edx
	jnz Lbb1032
Lbb1023:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1028
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 16(%rax)
	leaq -8(%rax), %rcx
Lbb1025:
	movq -8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1027
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, 16(%rax)
	addq $1, -88(%rax)
	jmp Lbb1025
Lbb1027:
	leaq 8(%rcx), %rax
	jmp Lbb1023
Lbb1028:
	leaq -8(%rax), %rcx
Lbb1029:
	movq -8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1031
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $1, 16(%rax)
	jmp Lbb1029
Lbb1031:
	leaq -88(%rcx), %rax
	jmp Lbb1013
Lbb1032:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	addq $1, 32(%rcx)
Lbb1033:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1038
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 16(%rax)
	addq $1, -88(%rax)
Lbb1035:
	leaq -8(%rax), %rdx
	movq -8(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1037
	movq %rdx, %rax
	addq $8, %rax
	jmp Lbb1033
Lbb1037:
	addq $-1, %rcx
	movq %rcx, -8(%rax)
	addq $1, 16(%rax)
	jmp Lbb1035
Lbb1038:
	leaq -8(%rax), %rcx
Lbb1039:
	movq -8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1041
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, 16(%rax)
	addq $1, -88(%rax)
	jmp Lbb1039
Lbb1041:
	leaq -8(%rcx), %rax
	movq %rax, %rcx
	jmp Lbb1022
Lbb1042:
	leaq 32(%rcx), %rax
	addq $-32, %rax
Lbb1043:
	movq 32(%rcx), %rdx
	testl %edx, %edx
	jnz Lbb1076
Lbb1044:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1047
Lbb1045:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb948
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1045
Lbb1047:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 32(%rax)
	addq $72, %rax
Lbb1048:
	cmpl $0, (%rax)
	jz Lbb1055
	addq $1, 8(%rax)
	leaq 24(%rax), %rcx
	addq $-16, %rcx
Lbb1050:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1054
Lbb1051:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1053
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 24(%rax)
	jmp Lbb1051
Lbb1053:
	leaq 64(%rcx), %rax
	jmp Lbb1048
Lbb1054:
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $-1, 8(%rax)
	jmp Lbb1050
Lbb1055:
	addq $1, -64(%rax)
	subq $72, %rax
Lbb1056:
	cmpl $0, (%rax)
	jz Lbb1044
	leaq 8(%rax), %rcx
Lbb1058:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz Lbb1067
Lbb1059:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz Lbb1063
Lbb1060:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1062
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 24(%rax)
	jmp Lbb1060
Lbb1062:
	leaq -96(%rcx), %rax
	jmp Lbb1056
Lbb1063:
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 24(%rax)
Lbb1064:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1066
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $-1, 24(%rax)
	addq $1, -80(%rax)
	jmp Lbb1064
Lbb1066:
	leaq -8(%rcx), %rax
	jmp Lbb1059
Lbb1067:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	addq $1, 32(%rcx)
Lbb1068:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz Lbb1072
Lbb1069:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1071
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $-1, 24(%rax)
	addq $1, -80(%rax)
	jmp Lbb1069
Lbb1071:
	leaq -16(%rcx), %rax
	movq %rax, %rcx
	jmp Lbb1058
Lbb1072:
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $-1, 24(%rax)
	addq $1, -80(%rax)
Lbb1073:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1075
	leaq -8(%rcx), %rax
	jmp Lbb1068
Lbb1075:
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 24(%rax)
	jmp Lbb1073
Lbb1076:
	addq $-1, %rdx
	movq %rdx, 32(%rcx)
	addq $1, 0(%rcx)
	jmp Lbb1043
Lbb1077:
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $1, 0(%rax)
	jmp Lbb1002
Lbb1078:
	leaq -32(%rdx), %rcx
Lbb1079:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb1081
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $1, 0(%rax)
	jmp Lbb1079
Lbb1081:
	movq %rcx, %rax
Lbb1082:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1115
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 32(%rax)
Lbb1084:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1086
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1084
Lbb1086:
	leaq 56(%rax), %rcx
	addq $-56, %rcx
Lbb1087:
	movq 56(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1114
Lbb1088:
	movq 0(%rax), %rdx
	testl %edx, %edx
	jz Lbb1090
	addq $-1, %rdx
	movq %rdx, 0(%rax)
	addq $1, 56(%rax)
	addq $1, 40(%rax)
	jmp Lbb1088
Lbb1090:
	leaq 72(%rcx), %rax
Lbb1091:
	cmpl $0, (%rax)
	jz Lbb1093
	addq $72, %rax
	jmp Lbb1091
Lbb1093:
	addq $-72, %rax
Lbb1094:
	cmpl $0, (%rax)
	jz Lbb1082
	leaq 8(%rax), %rcx
Lbb1096:
	movq (%rcx), %rdx
	leaq 8(%rcx), %rax
	testl %edx, %edx
	jnz Lbb1105
Lbb1097:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz Lbb1101
Lbb1098:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1100
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 24(%rax)
	jmp Lbb1098
Lbb1100:
	leaq -96(%rcx), %rax
	jmp Lbb1094
Lbb1101:
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 24(%rax)
Lbb1102:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1104
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $-1, 24(%rax)
	addq $1, -80(%rax)
	jmp Lbb1102
Lbb1104:
	leaq -8(%rcx), %rax
	jmp Lbb1097
Lbb1105:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	addq $1, 32(%rcx)
Lbb1106:
	movq (%rax), %rdx
	leaq 8(%rax), %rcx
	testl %edx, %edx
	jnz Lbb1110
Lbb1107:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1109
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $-1, 24(%rax)
	addq $1, -80(%rax)
	jmp Lbb1107
Lbb1109:
	leaq -16(%rcx), %rax
	movq %rax, %rcx
	jmp Lbb1096
Lbb1110:
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $-1, 24(%rax)
	addq $1, -80(%rax)
Lbb1111:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1113
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 24(%rax)
	jmp Lbb1111
Lbb1113:
	leaq -8(%rcx), %rax
	jmp Lbb1106
Lbb1114:
	addq $-1, %rdx
	movq %rdx, 56(%rax)
	addq $1, 0(%rax)
	jmp Lbb1087
Lbb1115:
	addq $72, %rax
Lbb1116:
	cmpl $0, (%rax)
	jz Lbb1122
Lbb1117:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1121
Lbb1118:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1120
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1118
Lbb1120:
	addq $72, %rax
	jmp Lbb1116
Lbb1121:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1117
Lbb1122:
	addq $-72, %rax
Lbb1123:
	cmpl $0, (%rax)
	jnz Lbb1355
Lbb1124:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1354
Lbb1125:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1127
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1125
Lbb1127:
	addq $72, %rax
Lbb1128:
	cmpl $0, (%rax)
	jz Lbb1135
	leaq 40(%rax), %rcx
	addq $-32, %rcx
Lbb1130:
	movq 40(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1134
Lbb1131:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1133
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 40(%rax)
	addq $1, 16(%rax)
	jmp Lbb1131
Lbb1133:
	leaq 64(%rcx), %rax
	jmp Lbb1128
Lbb1134:
	addq $-1, %rdx
	movq %rdx, 40(%rax)
	addq $1, 8(%rax)
	jmp Lbb1130
Lbb1135:
	addq $-72, %rax
Lbb1136:
	cmpl $0, (%rax)
	jz Lbb1138
	addq $-72, %rax
	jmp Lbb1136
Lbb1138:
	addq $72, %rax
Lbb1139:
	cmpl $0, (%rax)
	jz Lbb1146
	leaq 48(%rax), %rcx
	addq $-40, %rcx
Lbb1141:
	movq 48(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1145
Lbb1142:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1144
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 48(%rax)
	addq $1, 24(%rax)
	jmp Lbb1142
Lbb1144:
	leaq 64(%rcx), %rax
	jmp Lbb1139
Lbb1145:
	addq $-1, %rdx
	movq %rdx, 48(%rax)
	addq $1, 8(%rax)
	jmp Lbb1141
Lbb1146:
	addq $-72, %rax
Lbb1147:
	cmpl $0, (%rax)
	jz Lbb1149
	addq $-72, %rax
	jmp Lbb1147
Lbb1149:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	addq $15, 72(%rcx)
Lbb1150:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1174
Lbb1151:
	movq (%rax), %rdx
	movq %rax, %rcx
	addq $72, %rax
	testl %edx, %edx
	jnz Lbb1151
	movq %rcx, %rax
	leaq 1(%rdx), %rcx
	movq %rcx, (%rax)
Lbb1153:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1173
Lbb1154:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1172
Lbb1155:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1171
Lbb1156:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1170
Lbb1157:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1169
Lbb1158:
	movq 48(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1168
Lbb1159:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1167
Lbb1160:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1166
Lbb1161:
	movq 72(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1165
Lbb1162:
	cmpl $0, (%rax)
	jz Lbb1164
	addq $-72, %rax
	jmp Lbb1162
Lbb1164:
	movq %rax, %rcx
	addq $72, %rax
	addq $-1, 72(%rcx)
	jmp Lbb1150
Lbb1165:
	addq $-1, %rcx
	movq %rcx, 72(%rax)
	jmp Lbb1161
Lbb1166:
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb1160
Lbb1167:
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb1159
Lbb1168:
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb1158
Lbb1169:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1157
Lbb1170:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1156
Lbb1171:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1155
Lbb1172:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1154
Lbb1173:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1153
Lbb1174:
	addq $1, %rcx
	movq %rcx, (%rax)
Lbb1175:
	cmpl $0, (%rax)
	jz Lbb1177
	addq $1, 8(%rax)
	addq $72, %rax
	jmp Lbb1175
Lbb1177:
	addq $-72, %rax
Lbb1178:
	cmpl $0, (%rax)
	jz Lbb1180
	addq $-72, %rax
	jmp Lbb1178
Lbb1180:
	leaq 72(%rax), %rcx
Lbb1181:
	cmpl $0, (%rcx)
	jz Lbb1208
	addq $-1, 8(%rcx)
	leaq 40(%rcx), %rax
	addq $-32, %rax
Lbb1183:
	movq 40(%rcx), %rdx
	testl %edx, %edx
	jnz Lbb1207
Lbb1184:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1196
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 32(%rax)
	subq $8, %rax
Lbb1186:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1193
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 16(%rax), %rcx
	addq $-16, %rcx
Lbb1188:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1192
Lbb1189:
	movq 0(%rax), %rdx
	testl %edx, %edx
	jz Lbb1191
	addq $-1, %rdx
	movq %rdx, 0(%rax)
	addq $1, 16(%rax)
	addq $1, 32(%rax)
	jmp Lbb1189
Lbb1191:
	addq $1, %rdx
	movq %rdx, 0(%rax)
	leaq 72(%rcx), %rax
	jmp Lbb1186
Lbb1192:
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $1, 0(%rax)
	jmp Lbb1188
Lbb1193:
	addq $-64, %rax
Lbb1194:
	cmpl $0, (%rax)
	jz Lbb1184
	addq $-72, %rax
	jmp Lbb1194
Lbb1196:
	addq $72, %rax
Lbb1197:
	cmpl $0, (%rax)
	jz Lbb1199
	addq $72, %rax
	jmp Lbb1197
Lbb1199:
	addq $-72, %rax
Lbb1200:
	leaq 8(%rax), %rcx
	cmpl $0, (%rax)
	jz Lbb1204
Lbb1201:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1203
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 80(%rax)
	jmp Lbb1201
Lbb1203:
	leaq -80(%rcx), %rax
	jmp Lbb1200
Lbb1204:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1206
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 80(%rax)
	jmp Lbb1204
Lbb1206:
	addq $1, 0(%rax)
	addq $56, %rcx
	jmp Lbb1181
Lbb1207:
	addq $-1, %rdx
	movq %rdx, 40(%rcx)
	addq $1, 8(%rcx)
	jmp Lbb1183
Lbb1208:
	leaq -72(%rcx), %rax
Lbb1209:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1224
Lbb1210:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1212
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb1210
Lbb1212:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
Lbb1213:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1220
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, -32(%rax)
	leaq -24(%rax), %rcx
	addq $-8, %rcx
Lbb1215:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1219
Lbb1216:
	movq -32(%rax), %rdx
	testl %edx, %edx
	jz Lbb1218
	addq $-1, %rdx
	movq %rdx, -32(%rax)
	addq $1, -24(%rax)
	jmp Lbb1216
Lbb1218:
	leaq 32(%rcx), %rax
	jmp Lbb1213
Lbb1219:
	addq $-1, -32(%rax)
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $1, -72(%rax)
	jmp Lbb1215
Lbb1220:
	leaq -24(%rax), %rcx
Lbb1221:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jz Lbb1223
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $1, 0(%rax)
	jmp Lbb1221
Lbb1223:
	addq $1, -32(%rax)
	leaq -80(%rcx), %rax
	jmp Lbb1209
Lbb1224:
	addq $72, %rax
Lbb1225:
	cmpl $0, (%rax)
	jz Lbb1227
	addq $1, 8(%rax)
	addq $72, %rax
	jmp Lbb1225
Lbb1227:
	addq $-72, %rax
Lbb1228:
	cmpl $0, (%rax)
	jz Lbb1230
	addq $-72, %rax
	jmp Lbb1228
Lbb1230:
	leaq 72(%rax), %rcx
Lbb1231:
	cmpl $0, (%rcx)
	jz Lbb1258
	addq $-1, 8(%rcx)
	leaq 48(%rcx), %rax
	addq $-40, %rax
Lbb1233:
	movq 48(%rcx), %rdx
	testl %edx, %edx
	jnz Lbb1257
Lbb1234:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1246
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 40(%rax)
	subq $8, %rax
Lbb1236:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1243
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 24(%rax), %rcx
	addq $-24, %rcx
Lbb1238:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1242
Lbb1239:
	movq 0(%rax), %rdx
	testl %edx, %edx
	jz Lbb1241
	addq $-1, %rdx
	movq %rdx, 0(%rax)
	addq $1, 24(%rax)
	addq $1, 32(%rax)
	jmp Lbb1239
Lbb1241:
	addq $1, %rdx
	movq %rdx, 0(%rax)
	leaq 72(%rcx), %rax
	jmp Lbb1236
Lbb1242:
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $1, 0(%rax)
	jmp Lbb1238
Lbb1243:
	addq $-64, %rax
Lbb1244:
	cmpl $0, (%rax)
	jz Lbb1234
	addq $-72, %rax
	jmp Lbb1244
Lbb1246:
	addq $72, %rax
Lbb1247:
	cmpl $0, (%rax)
	jz Lbb1249
	addq $72, %rax
	jmp Lbb1247
Lbb1249:
	addq $-72, %rax
Lbb1250:
	leaq 16(%rax), %rcx
	cmpl $0, (%rax)
	jz Lbb1254
Lbb1251:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jz Lbb1253
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $1, 88(%rax)
	jmp Lbb1251
Lbb1253:
	leaq -88(%rcx), %rax
	jmp Lbb1250
Lbb1254:
	movq 16(%rax), %rdx
	testl %edx, %edx
	jz Lbb1256
	addq $-1, %rdx
	movq %rdx, 16(%rax)
	addq $1, 88(%rax)
	jmp Lbb1254
Lbb1256:
	addq $1, 0(%rax)
	addq $48, %rcx
	jmp Lbb1231
Lbb1257:
	addq $-1, %rdx
	movq %rdx, 48(%rcx)
	addq $1, 8(%rcx)
	jmp Lbb1233
Lbb1258:
	leaq -72(%rcx), %rax
Lbb1259:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1274
Lbb1260:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1262
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb1260
Lbb1262:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $32, %rax
Lbb1263:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1270
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, -32(%rax)
	leaq -24(%rax), %rcx
	addq $-8, %rcx
Lbb1265:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1269
Lbb1266:
	movq -32(%rax), %rdx
	testl %edx, %edx
	jz Lbb1268
	addq $-1, %rdx
	movq %rdx, -32(%rax)
	addq $1, -24(%rax)
	jmp Lbb1266
Lbb1268:
	leaq 32(%rcx), %rax
	jmp Lbb1263
Lbb1269:
	addq $-1, -32(%rax)
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $1, -72(%rax)
	jmp Lbb1265
Lbb1270:
	leaq -24(%rax), %rcx
Lbb1271:
	movq -24(%rax), %rdx
	testl %edx, %edx
	jz Lbb1273
	addq $-1, %rdx
	movq %rdx, -24(%rax)
	addq $1, 0(%rax)
	jmp Lbb1271
Lbb1273:
	addq $1, -32(%rax)
	leaq -80(%rcx), %rax
	jmp Lbb1259
Lbb1274:
	addq $72, %rax
Lbb1275:
	cmpl $0, (%rax)
	jz Lbb1280
	leaq 32(%rax), %rcx
Lbb1277:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb1279
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $1, -256(%rax)
	jmp Lbb1277
Lbb1279:
	leaq 40(%rcx), %rax
	jmp Lbb1275
Lbb1280:
	addq $-72, %rax
Lbb1281:
	cmpl $0, (%rax)
	jz Lbb1283
	addq $-72, %rax
	jmp Lbb1281
Lbb1283:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	addq $15, 72(%rcx)
Lbb1284:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1291
Lbb1285:
	cmpl $0, (%rax)
	jz Lbb1287
	addq $72, %rax
	jmp Lbb1285
Lbb1287:
	addq $-1, -72(%rax)
	subq $144, %rax
Lbb1288:
	cmpl $0, (%rax)
	jz Lbb1290
	addq $-72, %rax
	jmp Lbb1288
Lbb1290:
	movq %rax, %rcx
	leaq 72(%rcx), %rax
	addq $-1, 72(%rcx)
	jmp Lbb1284
Lbb1291:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $1, 168(%rax)
	addq $144, %rax
Lbb1292:
	cmpl $0, (%rax)
	jz Lbb1294
	addq $-72, %rax
	jmp Lbb1292
Lbb1294:
	leaq 72(%rax), %rcx
Lbb1295:
	cmpl $0, (%rcx)
	jz Lbb1343
	leaq 24(%rcx), %rax
	addq $-24, %rax
Lbb1297:
	movq 24(%rcx), %rdx
	testl %edx, %edx
	jz Lbb1299
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
	addq $-1, 0(%rcx)
	jmp Lbb1297
Lbb1299:
	addq $1, %rdx
	movq %rdx, 24(%rcx)
Lbb1300:
	movq (%rax), %rdx
	leaq 32(%rax), %rcx
	testl %edx, %edx
	jz Lbb1315
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $-1, 24(%rax)
	addq $-32, %rcx
Lbb1302:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb1304
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $1, 0(%rax)
	jmp Lbb1302
Lbb1304:
	movq %rcx, %rax
Lbb1305:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1300
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 32(%rax)
	subq $72, %rax
Lbb1307:
	cmpl $0, (%rax)
	jnz Lbb1314
Lbb1308:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1310
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1308
Lbb1310:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb1311:
	cmpl $0, (%rax)
	jz Lbb1313
	addq $72, %rax
	jmp Lbb1311
Lbb1313:
	addq $1, 8(%rax)
	jmp Lbb1305
Lbb1314:
	addq $-72, %rax
	jmp Lbb1307
Lbb1315:
	addq $1, %rdx
	movq %rdx, (%rax)
	addq $-32, %rcx
Lbb1316:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb1318
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $-1, 0(%rax)
	jmp Lbb1316
Lbb1318:
	xchgq %rcx, %rax
	addq $1, %rdx
	movq %rdx, 32(%rcx)
Lbb1319:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1336
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 32(%rax)
	leaq 24(%rax), %rcx
	addq $-24, %rcx
Lbb1321:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jz Lbb1323
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $1, 0(%rax)
	jmp Lbb1321
Lbb1323:
	movq %rcx, %rax
Lbb1324:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1319
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 24(%rax)
	subq $72, %rax
Lbb1326:
	cmpl $0, (%rax)
	jnz Lbb1335
Lbb1327:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1329
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1327
Lbb1329:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb1330:
	cmpl $0, (%rax)
	jnz Lbb1334
Lbb1331:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1333
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1331
Lbb1333:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1324
Lbb1334:
	addq $72, %rax
	jmp Lbb1330
Lbb1335:
	addq $-72, %rax
	jmp Lbb1326
Lbb1336:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb1337:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1342
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb1339:
	cmpl $0, (%rax)
	jz Lbb1341
	addq $72, %rax
	jmp Lbb1339
Lbb1341:
	addq $-64, %rax
	jmp Lbb1337
Lbb1342:
	leaq 64(%rax), %rcx
	jmp Lbb1295
Lbb1343:
	leaq -72(%rcx), %rax
Lbb1344:
	cmpl $0, (%rax)
	jz Lbb1346
	addq $-72, %rax
	jmp Lbb1344
Lbb1346:
	addq $-1, 16(%rax)
	leaq 32(%rax), %rcx
	addq $-32, %rcx
Lbb1347:
	movq 32(%rax), %rdx
	testl %edx, %edx
	jz Lbb1349
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $1, 0(%rax)
	jmp Lbb1347
Lbb1349:
	leaq 16(%rcx), %rsi
Lbb1350:
	movq 0(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb291
	addq $-1, %rcx
	movq %rcx, 0(%rax)
	addq $1, 32(%rax)
Lbb1352:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1350
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1352
Lbb1354:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1124
Lbb1355:
	addq $-72, %rax
	jmp Lbb1123
Lbb1356:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb912
Lbb1357:
	addq $-72, %rax
	jmp Lbb911
Lbb1358:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	addq $1, 32(%rcx)
Lbb1359:
	cmpl $0, (%rax)
	jz Lbb1366
	addq $1, 8(%rax)
	leaq 24(%rax), %rcx
	addq $-16, %rcx
Lbb1361:
	movq 24(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1365
Lbb1362:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1364
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 24(%rax)
	jmp Lbb1362
Lbb1364:
	leaq 64(%rcx), %rax
	jmp Lbb1359
Lbb1365:
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	addq $-1, 8(%rax)
	jmp Lbb1361
Lbb1366:
	addq $1, -64(%rax)
	subq $72, %rax
Lbb1367:
	cmpl $0, (%rax)
	jz Lbb1389
	leaq 8(%rax), %rcx
Lbb1369:
	movq (%rcx), %rdx
	leaq 24(%rcx), %rax
	testl %edx, %edx
	jnz Lbb1379
Lbb1370:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1375
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, -16(%rax)
	leaq -8(%rax), %rcx
Lbb1372:
	movq -8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1374
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, -16(%rax)
	addq $1, -96(%rax)
	jmp Lbb1372
Lbb1374:
	leaq 8(%rcx), %rax
	jmp Lbb1370
Lbb1375:
	leaq -8(%rax), %rcx
Lbb1376:
	movq -8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1378
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $1, -16(%rax)
	jmp Lbb1376
Lbb1378:
	leaq -96(%rcx), %rax
	jmp Lbb1367
Lbb1379:
	addq $-1, %rdx
	movq %rdx, (%rcx)
	addq $1, 8(%rcx)
Lbb1380:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1385
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, -16(%rax)
	addq $1, -96(%rax)
	leaq -8(%rax), %rcx
Lbb1382:
	movq -8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1384
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $1, -16(%rax)
	jmp Lbb1382
Lbb1384:
	leaq 8(%rcx), %rax
	jmp Lbb1380
Lbb1385:
	leaq -8(%rax), %rcx
Lbb1386:
	movq -8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1388
	addq $-1, %rdx
	movq %rdx, -8(%rax)
	addq $-1, -16(%rax)
	addq $1, -96(%rax)
	jmp Lbb1386
Lbb1388:
	leaq -16(%rcx), %rax
	movq %rax, %rcx
	jmp Lbb1369
Lbb1389:
	addq $1, 40(%rax)
	movq %rax, %rcx
	jmp Lbb901
Lbb1390:
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $1, 0(%rax)
	jmp Lbb900
Lbb1391:
	addq $-1, %rdx
	movq %rdx, 24(%rcx)
	addq $1, 0(%rcx)
	jmp Lbb868
Lbb1392:
	addq $-72, %rax
	jmp Lbb804
Lbb1393:
	addq $-1, %rdx
	movq %rdx, 24(%rax)
	jmp Lbb697
Lbb1394:
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb696
Lbb1395:
	addq $-1, %rdx
	movq %rdx, 32(%rax)
	addq $1, 0(%rax)
	jmp Lbb668
Lbb1396:
	addq $-1, %rcx
	movq %rcx, -48(%rax)
	addq $1, -8(%rax)
	jmp Lbb535
Lbb1397:
	addq $-72, %rax
	jmp Lbb314
Lbb1398:
	addq $1, -16(%rsi)
	leaq 16(%rsi), %rax
	addq $-32, %rax
Lbb1399:
	movq 16(%rsi), %rcx
	testl %ecx, %ecx
	jz Lbb1401
	addq $-1, %rcx
	movq %rcx, 16(%rsi)
	addq $-1, -16(%rsi)
	jmp Lbb1399
Lbb1401:
	addq $1, %rcx
	movq %rcx, 16(%rsi)
	leaq 32(%rax), %rdi
Lbb1402:
	movq -16(%rsi), %rax
	testl %eax, %eax
	jnz Lbb1616
Lbb1403:
	movq 16(%rsi), %rax
	testl %eax, %eax
	jnz Lbb1615
Lbb1404:
	movq -8(%rsi), %rcx
	testl %ecx, %ecx
	jnz Lbb1614
Lbb1405:
	movq 0(%rsi), %rcx
	testl %ecx, %ecx
	jnz Lbb1613
Lbb1406:
	movq 8(%rsi), %rcx
	testl %ecx, %ecx
	jnz Lbb1612
Lbb1407:
	testl %eax, %eax
	jnz Lbb1611
Lbb1408:
	movq 24(%rsi), %rax
	testl %eax, %eax
	jnz Lbb1610
Lbb1409:
	movq 32(%rsi), %rax
	testl %eax, %eax
	jz Lbb1411
	addq $-1, %rax
	movq %rax, 32(%rsi)
	jmp Lbb1409
Lbb1411:
	leaq 40(%rdi), %rax
Lbb1412:
	cmpl $0, (%rax)
	jz Lbb1426
Lbb1413:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1425
Lbb1414:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1424
Lbb1415:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1423
Lbb1416:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1422
Lbb1417:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jnz Lbb1421
Lbb1418:
	movq 48(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1420
	addq $-1, %rcx
	movq %rcx, 48(%rax)
	jmp Lbb1418
Lbb1420:
	addq $72, %rax
	jmp Lbb1412
Lbb1421:
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1417
Lbb1422:
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1416
Lbb1423:
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1415
Lbb1424:
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1414
Lbb1425:
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1413
Lbb1426:
	addq $-72, %rax
Lbb1427:
	cmpl $0, (%rax)
	jz Lbb1429
	addq $-72, %rax
	jmp Lbb1427
Lbb1429:
	addq $72, %rax
Lbb1430:
	cmpl $0, (%rax)
	jz Lbb1434
Lbb1431:
	movq 40(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1433
	addq $-1, %rcx
	movq %rcx, 40(%rax)
	jmp Lbb1431
Lbb1433:
	addq $72, %rax
	jmp Lbb1430
Lbb1434:
	addq $-72, %rax
Lbb1435:
	cmpl $0, (%rax)
	jz Lbb1437
	addq $-72, %rax
	jmp Lbb1435
Lbb1437:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	addq $11, 8(%rcx)
Lbb1438:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1443
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 72(%rax), %rcx
Lbb1440:
	movq (%rax), %rdx
	testl %edx, %edx
	jz Lbb1442
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 72(%rax)
	jmp Lbb1440
Lbb1442:
	movq %rcx, %rax
	jmp Lbb1438
Lbb1443:
	addq $1, 32(%rax)
	addq $1, 104(%rax)
	subq $8, %rax
Lbb1444:
	cmpl $0, (%rax)
	jz Lbb1446
	addq $-72, %rax
	jmp Lbb1444
Lbb1446:
	leaq 56(%rax), %rcx
	addq $-56, %rcx
Lbb1447:
	movq 56(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1609
Lbb1448:
	movq (%rcx), %rax
	leaq 56(%rcx), %rdx
	testl %eax, %eax
	jz Lbb1468
	addq $-1, %rax
	movq %rax, (%rcx)
	movq 56(%rcx), %rax
	addq $1, %rax
	movq %rax, 56(%rcx)
Lbb1450:
	testl %eax, %eax
	jz Lbb1452
	addq $-1, %rax
	movq %rax, 56(%rcx)
	jmp Lbb1450
Lbb1452:
	leaq 72(%rcx), %rax
Lbb1453:
	cmpl $0, (%rax)
	jz Lbb1455
	addq $72, %rax
	jmp Lbb1453
Lbb1455:
	leaq -72(%rax), %rcx
Lbb1456:
	cmpl $0, (%rcx)
	jz Lbb1448
	leaq 56(%rcx), %rax
	addq $-48, %rax
Lbb1458:
	movq 56(%rcx), %rdx
	testl %edx, %edx
	jnz Lbb1467
Lbb1459:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1466
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 48(%rax)
	subq $8, %rax
Lbb1461:
	cmpl $0, (%rax)
	jnz Lbb1465
Lbb1462:
	movq 56(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1464
	addq $-1, %rcx
	movq %rcx, 56(%rax)
	jmp Lbb1462
Lbb1464:
	addq $1, %rcx
	movq %rcx, 56(%rax)
	addq $80, %rax
	jmp Lbb1459
Lbb1465:
	addq $-72, %rax
	jmp Lbb1461
Lbb1466:
	leaq -80(%rax), %rcx
	jmp Lbb1456
Lbb1467:
	addq $-1, %rdx
	movq %rdx, 56(%rcx)
	addq $1, 8(%rcx)
	jmp Lbb1458
Lbb1468:
	leaq -56(%rdx), %rax
Lbb1469:
	movq 56(%rcx), %rdx
	testl %edx, %edx
	jz Lbb1471
	addq $-1, %rdx
	movq %rdx, 56(%rcx)
	addq $1, 0(%rcx)
	jmp Lbb1469
Lbb1471:
	movq %rax, %rcx
Lbb1472:
	movq (%rcx), %rax
	leaq 56(%rcx), %rdx
	testl %eax, %eax
	jz Lbb1510
	addq $-1, %rax
	movq %rax, (%rcx)
	addq $1, 56(%rcx)
	leaq 72(%rcx), %rax
Lbb1474:
	cmpl $0, (%rax)
	jz Lbb1481
	addq $1, 8(%rax)
	leaq 40(%rax), %rcx
	addq $-32, %rcx
Lbb1476:
	movq 40(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1480
Lbb1477:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1479
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 40(%rax)
	jmp Lbb1477
Lbb1479:
	leaq 64(%rcx), %rax
	jmp Lbb1474
Lbb1480:
	addq $-1, %rdx
	movq %rdx, 40(%rax)
	addq $-1, 8(%rax)
	jmp Lbb1476
Lbb1481:
	addq $1, -16(%rax)
	subq $72, %rax
Lbb1482:
	cmpl $0, (%rax)
	jz Lbb1487
	leaq 40(%rax), %rcx
Lbb1484:
	movq 40(%rax), %rdx
	testl %edx, %edx
	jz Lbb1486
	addq $-1, %rdx
	movq %rdx, 40(%rax)
	addq $1, 56(%rax)
	jmp Lbb1484
Lbb1486:
	leaq -112(%rcx), %rax
	jmp Lbb1482
Lbb1487:
	addq $72, %rax
Lbb1488:
	cmpl $0, (%rax)
	jz Lbb1490
	addq $72, %rax
	jmp Lbb1488
Lbb1490:
	leaq -72(%rax), %rcx
Lbb1491:
	movq (%rcx), %rdx
	leaq 56(%rcx), %rax
	testl %edx, %edx
	jz Lbb1506
Lbb1492:
	movq 8(%rcx), %rsi
	testl %esi, %esi
	jz Lbb1494
	addq $-1, %rsi
	movq %rsi, 8(%rcx)
	jmp Lbb1492
Lbb1494:
	addq $-1, %rdx
	movq %rdx, (%rcx)
Lbb1495:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1502
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, -56(%rax)
	leaq -48(%rax), %rcx
	addq $-8, %rcx
Lbb1497:
	movq -48(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1501
Lbb1498:
	movq -56(%rax), %rdx
	testl %edx, %edx
	jz Lbb1500
	addq $-1, %rdx
	movq %rdx, -56(%rax)
	addq $1, -48(%rax)
	jmp Lbb1498
Lbb1500:
	leaq 56(%rcx), %rax
	jmp Lbb1495
Lbb1501:
	addq $-1, -56(%rax)
	addq $-1, %rdx
	movq %rdx, -48(%rax)
	addq $1, -72(%rax)
	jmp Lbb1497
Lbb1502:
	leaq -48(%rax), %rcx
Lbb1503:
	movq -48(%rax), %rdx
	testl %edx, %edx
	jz Lbb1505
	addq $-1, %rdx
	movq %rdx, -48(%rax)
	addq $1, 0(%rax)
	jmp Lbb1503
Lbb1505:
	addq $1, -56(%rax)
	subq $80, %rcx
	jmp Lbb1491
Lbb1506:
	addq $-1, 56(%rcx)
Lbb1507:
	movq 24(%rcx), %rax
	testl %eax, %eax
	jz Lbb1509
	addq $-1, %rax
	movq %rax, 24(%rcx)
	jmp Lbb1507
Lbb1509:
	addq $1, %rax
	movq %rax, 24(%rcx)
	jmp Lbb1472
Lbb1510:
	addq $1, %rax
	movq %rax, (%rcx)
	leaq -56(%rdx), %rax
Lbb1511:
	movq 56(%rcx), %rdx
	testl %edx, %edx
	jz Lbb1513
	addq $-1, %rdx
	movq %rdx, 56(%rcx)
	addq $-1, 0(%rcx)
	jmp Lbb1511
Lbb1513:
	addq $1, %rdx
	movq %rdx, 56(%rcx)
Lbb1514:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1608
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 56(%rax)
	addq $72, %rax
Lbb1516:
	cmpl $0, (%rax)
	jz Lbb1521
	leaq 40(%rax), %rcx
Lbb1518:
	movq 40(%rax), %rdx
	testl %edx, %edx
	jz Lbb1520
	addq $-1, %rdx
	movq %rdx, 40(%rax)
	addq $1, 56(%rax)
	jmp Lbb1518
Lbb1520:
	leaq 32(%rcx), %rax
	jmp Lbb1516
Lbb1521:
	addq $-72, %rax
Lbb1522:
	movq (%rax), %rcx
	leaq 8(%rax), %rdx
	testl %ecx, %ecx
	jz Lbb1536
Lbb1523:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1525
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb1523
Lbb1525:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $56, %rax
Lbb1526:
	movq (%rax), %rdx
	leaq -48(%rax), %rcx
	testl %edx, %edx
	jnz Lbb1530
Lbb1527:
	movq -48(%rax), %rdx
	testl %edx, %edx
	jz Lbb1529
	addq $-1, %rdx
	movq %rdx, -48(%rax)
	addq $1, 0(%rax)
	jmp Lbb1527
Lbb1529:
	addq $1, -56(%rax)
	leaq -80(%rcx), %rax
	jmp Lbb1522
Lbb1530:
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, -56(%rax)
	addq $-8, %rcx
Lbb1531:
	movq -48(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1535
Lbb1532:
	movq -56(%rax), %rdx
	testl %edx, %edx
	jz Lbb1534
	addq $-1, %rdx
	movq %rdx, -56(%rax)
	addq $1, -48(%rax)
	jmp Lbb1532
Lbb1534:
	leaq 56(%rcx), %rax
	jmp Lbb1526
Lbb1535:
	addq $-1, -56(%rax)
	addq $-1, %rdx
	movq %rdx, -48(%rax)
	addq $1, -72(%rax)
	jmp Lbb1531
Lbb1536:
	movq %rax, %rcx
	movq %rdx, %rax
	addq $5, 8(%rcx)
Lbb1537:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1542
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 72(%rax), %rcx
Lbb1539:
	movq (%rax), %rdx
	testl %edx, %edx
	jz Lbb1541
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 72(%rax)
	jmp Lbb1539
Lbb1541:
	movq %rcx, %rax
	jmp Lbb1537
Lbb1542:
	addq $1, 32(%rax)
	subq $8, %rax
Lbb1543:
	cmpl $0, (%rax)
	jz Lbb1545
	addq $-72, %rax
	jmp Lbb1543
Lbb1545:
	leaq 72(%rax), %rcx
Lbb1546:
	cmpl $0, (%rcx)
	jz Lbb1594
	leaq 40(%rcx), %rax
	addq $-40, %rax
Lbb1548:
	movq 40(%rcx), %rdx
	testl %edx, %edx
	jz Lbb1550
	addq $-1, %rdx
	movq %rdx, 40(%rcx)
	addq $-1, 0(%rcx)
	jmp Lbb1548
Lbb1550:
	addq $1, %rdx
	movq %rdx, 40(%rcx)
Lbb1551:
	movq (%rax), %rdx
	leaq 56(%rax), %rcx
	testl %edx, %edx
	jz Lbb1566
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $-1, 40(%rax)
Lbb1553:
	movq 56(%rax), %rdx
	testl %edx, %edx
	jz Lbb1555
	addq $-1, %rdx
	movq %rdx, 56(%rax)
	addq $1, 0(%rax)
	jmp Lbb1553
Lbb1555:
	leaq -56(%rcx), %rax
Lbb1556:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1551
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 56(%rax)
	subq $72, %rax
Lbb1558:
	cmpl $0, (%rax)
	jnz Lbb1565
Lbb1559:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1561
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1559
Lbb1561:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb1562:
	cmpl $0, (%rax)
	jz Lbb1564
	addq $72, %rax
	jmp Lbb1562
Lbb1564:
	addq $1, 8(%rax)
	jmp Lbb1556
Lbb1565:
	addq $-72, %rax
	jmp Lbb1558
Lbb1566:
	addq $1, %rdx
	movq %rdx, (%rax)
Lbb1567:
	movq 56(%rax), %rdx
	testl %edx, %edx
	jz Lbb1569
	addq $-1, %rdx
	movq %rdx, 56(%rax)
	addq $-1, 0(%rax)
	jmp Lbb1567
Lbb1569:
	addq $1, %rdx
	movq %rdx, 56(%rax)
	leaq -56(%rcx), %rax
Lbb1570:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1587
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 56(%rax)
	leaq 40(%rax), %rcx
	addq $-40, %rcx
Lbb1572:
	movq 40(%rax), %rdx
	testl %edx, %edx
	jz Lbb1574
	addq $-1, %rdx
	movq %rdx, 40(%rax)
	addq $1, 0(%rax)
	jmp Lbb1572
Lbb1574:
	movq %rcx, %rax
Lbb1575:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1570
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 40(%rax)
	subq $72, %rax
Lbb1577:
	cmpl $0, (%rax)
	jnz Lbb1586
Lbb1578:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1580
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1578
Lbb1580:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb1581:
	cmpl $0, (%rax)
	jnz Lbb1585
Lbb1582:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1584
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1582
Lbb1584:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1575
Lbb1585:
	addq $72, %rax
	jmp Lbb1581
Lbb1586:
	subq $72, %rax
	jmp Lbb1577
Lbb1587:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb1588:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1593
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb1590:
	cmpl $0, (%rax)
	jz Lbb1592
	addq $72, %rax
	jmp Lbb1590
Lbb1592:
	addq $-64, %rax
	jmp Lbb1588
Lbb1593:
	leaq 64(%rax), %rcx
	jmp Lbb1546
Lbb1594:
	leaq -72(%rcx), %rax
Lbb1595:
	cmpl $0, (%rax)
	jnz Lbb1607
Lbb1596:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1598
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1596
Lbb1598:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	addq $5, 8(%rcx)
Lbb1599:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1604
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 72(%rax), %rcx
Lbb1601:
	movq (%rax), %rdx
	testl %edx, %edx
	jz Lbb1603
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 72(%rax)
	jmp Lbb1601
Lbb1603:
	movq %rcx, %rax
	jmp Lbb1599
Lbb1604:
	addq $-1, 32(%rax)
	subq $8, %rax
Lbb1605:
	cmpl $0, (%rax)
	jz Lbb1514
	subq $72, %rax
	jmp Lbb1605
Lbb1607:
	addq $-72, %rax
	jmp Lbb1595
Lbb1608:
	leaq 24(%rax), %rcx
	jmp Lbb59
Lbb1609:
	addq $-1, %rdx
	movq %rdx, 56(%rax)
	addq $1, 0(%rax)
	jmp Lbb1447
Lbb1610:
	addq $-1, %rax
	movq %rax, 24(%rsi)
	jmp Lbb1408
Lbb1611:
	addq $-1, %rax
	movq %rax, 16(%rsi)
	jmp Lbb1407
Lbb1612:
	addq $-1, %rcx
	movq %rcx, 8(%rsi)
	jmp Lbb1406
Lbb1613:
	addq $-1, %rcx
	movq %rcx, 0(%rsi)
	jmp Lbb1405
Lbb1614:
	addq $-1, %rcx
	movq %rcx, -8(%rsi)
	jmp Lbb1404
Lbb1615:
	addq $-1, %rax
	movq %rax, 16(%rsi)
	movq -40(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	jmp Lbb1403
Lbb1616:
	addq $-1, %rax
	movq %rax, -16(%rsi)
	addq $-1, 16(%rsi)
	movq -32(%rsi), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
	jmp Lbb1402
Lbb1617:
	addq $-1, %rcx
	movq %rcx, 0(%rax)
	addq $1, 32(%rax)
Lbb1618:
	movq 16(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb290
	addq $-1, %rcx
	movq %rcx, 16(%rax)
	jmp Lbb1618
Lbb1620:
	addq $-1, %rdx
	movq %rdx, 56(%rax)
	addq $1, 0(%rax)
	jmp Lbb83
Lbb1621:
	addq $-1, %rax
	movq %rax, (%rcx)
	jmp Lbb60
Lbb1622:
	movq -32(%rcx), %rcx
	subq $32, %rsp
	callq putchar
	subq $-32, %rsp
Lbb1623:
	cmpl $0, (%rsi)
	jz Lbb1627
Lbb1624:
	movq 48(%rsi), %rax
	testl %eax, %eax
	jz Lbb1626
	addq $-1, %rax
	movq %rax, 48(%rsi)
	jmp Lbb1624
Lbb1626:
	addq $72, %rsi
	jmp Lbb1623
Lbb1627:
	leaq -72(%rsi), %rax
Lbb1628:
	cmpl $0, (%rax)
	jz Lbb1630
	addq $-72, %rax
	jmp Lbb1628
Lbb1630:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	addq $10, 8(%rcx)
Lbb1631:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1636
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 72(%rax), %rcx
Lbb1633:
	movq (%rax), %rdx
	testl %edx, %edx
	jz Lbb1635
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 72(%rax)
	jmp Lbb1633
Lbb1635:
	movq %rcx, %rax
	jmp Lbb1631
Lbb1636:
	addq $1, 40(%rax)
	addq $1, 112(%rax)
	subq $8, %rax
Lbb1637:
	cmpl $0, (%rax)
	jz Lbb1639
	addq $-72, %rax
	jmp Lbb1637
Lbb1639:
	leaq 64(%rax), %rcx
Lbb1640:
	movq 64(%rax), %rdx
	testl %edx, %edx
	jz Lbb1642
	addq $-1, %rdx
	movq %rdx, 64(%rax)
	addq $1, 0(%rax)
	jmp Lbb1640
Lbb1642:
	addq $-64, %rcx
Lbb1643:
	movq (%rcx), %rax
	leaq 64(%rcx), %rdx
	testl %eax, %eax
	jz Lbb1663
	addq $-1, %rax
	movq %rax, (%rcx)
	movq 64(%rcx), %rax
	addq $1, %rax
	movq %rax, 64(%rcx)
Lbb1645:
	testl %eax, %eax
	jz Lbb1647
	addq $-1, %rax
	movq %rax, 64(%rcx)
	jmp Lbb1645
Lbb1647:
	leaq 72(%rcx), %rax
Lbb1648:
	cmpl $0, (%rax)
	jz Lbb1650
	addq $72, %rax
	jmp Lbb1648
Lbb1650:
	leaq -72(%rax), %rcx
Lbb1651:
	cmpl $0, (%rcx)
	jz Lbb1643
	leaq 64(%rcx), %rax
	addq $-56, %rax
Lbb1653:
	movq 64(%rcx), %rdx
	testl %edx, %edx
	jnz Lbb1662
Lbb1654:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1661
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 56(%rax)
	subq $8, %rax
Lbb1656:
	cmpl $0, (%rax)
	jnz Lbb1660
Lbb1657:
	movq 64(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1659
	addq $-1, %rcx
	movq %rcx, 64(%rax)
	jmp Lbb1657
Lbb1659:
	addq $1, %rcx
	movq %rcx, 64(%rax)
	addq $80, %rax
	jmp Lbb1654
Lbb1660:
	addq $-72, %rax
	jmp Lbb1656
Lbb1661:
	leaq -80(%rax), %rcx
	jmp Lbb1651
Lbb1662:
	addq $-1, %rdx
	movq %rdx, 64(%rcx)
	addq $1, 8(%rcx)
	jmp Lbb1653
Lbb1663:
	movq %rdx, %rax
Lbb1664:
	movq 64(%rcx), %rdx
	testl %edx, %edx
	jz Lbb1666
	addq $-1, %rdx
	movq %rdx, 64(%rcx)
	addq $1, 0(%rcx)
	jmp Lbb1664
Lbb1666:
	movq %rax, %rdx
	leaq -64(%rdx), %rcx
Lbb1667:
	movq (%rcx), %rax
	leaq 64(%rcx), %rdx
	testl %eax, %eax
	jz Lbb1705
	addq $-1, %rax
	movq %rax, (%rcx)
	addq $1, 64(%rcx)
	leaq 72(%rcx), %rax
Lbb1669:
	cmpl $0, (%rax)
	jz Lbb1676
	addq $1, 8(%rax)
	leaq 48(%rax), %rcx
	addq $-40, %rcx
Lbb1671:
	movq 48(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1675
Lbb1672:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1674
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	addq $1, 48(%rax)
	jmp Lbb1672
Lbb1674:
	leaq 64(%rcx), %rax
	jmp Lbb1669
Lbb1675:
	addq $-1, %rdx
	movq %rdx, 48(%rax)
	addq $-1, 8(%rax)
	jmp Lbb1671
Lbb1676:
	addq $1, -8(%rax)
	subq $72, %rax
Lbb1677:
	cmpl $0, (%rax)
	jz Lbb1682
	leaq 48(%rax), %rcx
Lbb1679:
	movq 48(%rax), %rdx
	testl %edx, %edx
	jz Lbb1681
	addq $-1, %rdx
	movq %rdx, 48(%rax)
	addq $1, 64(%rax)
	jmp Lbb1679
Lbb1681:
	leaq -120(%rcx), %rax
	jmp Lbb1677
Lbb1682:
	addq $72, %rax
Lbb1683:
	cmpl $0, (%rax)
	jz Lbb1685
	addq $72, %rax
	jmp Lbb1683
Lbb1685:
	leaq -72(%rax), %rcx
Lbb1686:
	movq (%rcx), %rdx
	leaq 64(%rcx), %rax
	testl %edx, %edx
	jz Lbb1701
Lbb1687:
	movq 8(%rcx), %rsi
	testl %esi, %esi
	jz Lbb1689
	addq $-1, %rsi
	movq %rsi, 8(%rcx)
	jmp Lbb1687
Lbb1689:
	addq $-1, %rdx
	movq %rdx, (%rcx)
Lbb1690:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1697
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, -64(%rax)
	leaq -56(%rax), %rcx
	addq $-8, %rcx
Lbb1692:
	movq -56(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1696
Lbb1693:
	movq -64(%rax), %rdx
	testl %edx, %edx
	jz Lbb1695
	addq $-1, %rdx
	movq %rdx, -64(%rax)
	addq $1, -56(%rax)
	jmp Lbb1693
Lbb1695:
	leaq 64(%rcx), %rax
	jmp Lbb1690
Lbb1696:
	addq $-1, -64(%rax)
	addq $-1, %rdx
	movq %rdx, -56(%rax)
	addq $1, -72(%rax)
	jmp Lbb1692
Lbb1697:
	leaq -56(%rax), %rcx
Lbb1698:
	movq -56(%rax), %rdx
	testl %edx, %edx
	jz Lbb1700
	addq $-1, %rdx
	movq %rdx, -56(%rax)
	addq $1, 0(%rax)
	jmp Lbb1698
Lbb1700:
	addq $1, -64(%rax)
	subq $80, %rcx
	jmp Lbb1686
Lbb1701:
	addq $-1, 64(%rcx)
Lbb1702:
	movq 24(%rcx), %rax
	testl %eax, %eax
	jz Lbb1704
	addq $-1, %rax
	movq %rax, 24(%rcx)
	jmp Lbb1702
Lbb1704:
	addq $1, %rax
	movq %rax, 24(%rcx)
	jmp Lbb1667
Lbb1705:
	addq $1, %rax
	movq %rax, (%rcx)
	leaq -64(%rdx), %rax
Lbb1706:
	movq 64(%rcx), %rdx
	testl %edx, %edx
	jz Lbb1708
	addq $-1, %rdx
	movq %rdx, 64(%rcx)
	addq $-1, 0(%rcx)
	jmp Lbb1706
Lbb1708:
	addq $1, %rdx
	movq %rdx, 64(%rcx)
Lbb1709:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1803
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 64(%rax)
	addq $72, %rax
Lbb1711:
	cmpl $0, (%rax)
	jz Lbb1716
	leaq 48(%rax), %rcx
Lbb1713:
	movq 48(%rax), %rdx
	testl %edx, %edx
	jz Lbb1715
	addq $-1, %rdx
	movq %rdx, 48(%rax)
	addq $1, 64(%rax)
	jmp Lbb1713
Lbb1715:
	leaq 24(%rcx), %rax
	jmp Lbb1711
Lbb1716:
	addq $-72, %rax
Lbb1717:
	movq (%rax), %rcx
	leaq 8(%rax), %rdx
	testl %ecx, %ecx
	jz Lbb1731
Lbb1718:
	movq 8(%rax), %rdx
	testl %edx, %edx
	jz Lbb1720
	addq $-1, %rdx
	movq %rdx, 8(%rax)
	jmp Lbb1718
Lbb1720:
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $64, %rax
Lbb1721:
	movq (%rax), %rdx
	leaq -56(%rax), %rcx
	testl %edx, %edx
	jnz Lbb1725
Lbb1722:
	movq -56(%rax), %rdx
	testl %edx, %edx
	jz Lbb1724
	addq $-1, %rdx
	movq %rdx, -56(%rax)
	addq $1, 0(%rax)
	jmp Lbb1722
Lbb1724:
	addq $1, -64(%rax)
	leaq -80(%rcx), %rax
	jmp Lbb1717
Lbb1725:
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, -64(%rax)
	addq $-8, %rcx
Lbb1726:
	movq -56(%rax), %rdx
	testl %edx, %edx
	jnz Lbb1730
Lbb1727:
	movq -64(%rax), %rdx
	testl %edx, %edx
	jz Lbb1729
	addq $-1, %rdx
	movq %rdx, -64(%rax)
	addq $1, -56(%rax)
	jmp Lbb1727
Lbb1729:
	leaq 64(%rcx), %rax
	jmp Lbb1721
Lbb1730:
	addq $-1, -64(%rax)
	addq $-1, %rdx
	movq %rdx, -56(%rax)
	addq $1, -72(%rax)
	jmp Lbb1726
Lbb1731:
	movq %rax, %rcx
	movq %rdx, %rax
	addq $5, 8(%rcx)
Lbb1732:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1737
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 72(%rax), %rcx
Lbb1734:
	movq (%rax), %rdx
	testl %edx, %edx
	jz Lbb1736
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 72(%rax)
	jmp Lbb1734
Lbb1736:
	movq %rcx, %rax
	jmp Lbb1732
Lbb1737:
	addq $1, 40(%rax)
	addq $1, 256(%rax)
	addq $208, %rax
Lbb1738:
	cmpl $0, (%rax)
	jz Lbb1740
	addq $-72, %rax
	jmp Lbb1738
Lbb1740:
	addq $72, %rax
Lbb1741:
	cmpl $0, (%rax)
	jz Lbb1789
	leaq 48(%rax), %rcx
Lbb1743:
	movq 48(%rax), %rdx
	testl %edx, %edx
	jz Lbb1745
	addq $-1, %rdx
	movq %rdx, 48(%rax)
	addq $-1, 0(%rax)
	jmp Lbb1743
Lbb1745:
	addq $1, %rdx
	movq %rdx, 48(%rax)
	leaq -48(%rcx), %rax
Lbb1746:
	movq (%rax), %rdx
	leaq 64(%rax), %rcx
	testl %edx, %edx
	jz Lbb1761
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $-1, 48(%rax)
	addq $-64, %rcx
Lbb1748:
	movq 64(%rax), %rdx
	testl %edx, %edx
	jz Lbb1750
	addq $-1, %rdx
	movq %rdx, 64(%rax)
	addq $1, 0(%rax)
	jmp Lbb1748
Lbb1750:
	movq %rcx, %rax
Lbb1751:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1746
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 64(%rax)
	subq $72, %rax
Lbb1753:
	cmpl $0, (%rax)
	jnz Lbb1760
Lbb1754:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1756
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1754
Lbb1756:
	addq $1, %rcx
	movq %rcx, 32(%rax)
	addq $72, %rax
Lbb1757:
	cmpl $0, (%rax)
	jz Lbb1759
	addq $72, %rax
	jmp Lbb1757
Lbb1759:
	addq $1, 8(%rax)
	jmp Lbb1751
Lbb1760:
	subq $72, %rax
	jmp Lbb1753
Lbb1761:
	addq $1, %rdx
	movq %rdx, (%rax)
	addq $-64, %rcx
Lbb1762:
	movq 64(%rax), %rdx
	testl %edx, %edx
	jz Lbb1764
	addq $-1, %rdx
	movq %rdx, 64(%rax)
	addq $-1, 0(%rax)
	jmp Lbb1762
Lbb1764:
	xchgq %rcx, %rax
	addq $1, %rdx
	movq %rdx, 64(%rcx)
Lbb1765:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1782
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-1, 64(%rax)
	leaq 48(%rax), %rcx
	addq $-48, %rcx
Lbb1767:
	movq 48(%rax), %rdx
	testl %edx, %edx
	jz Lbb1769
	addq $-1, %rdx
	movq %rdx, 48(%rax)
	addq $1, 0(%rax)
	jmp Lbb1767
Lbb1769:
	movq %rcx, %rax
Lbb1770:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1765
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $1, 48(%rax)
	subq $72, %rax
Lbb1772:
	cmpl $0, (%rax)
	jnz Lbb1781
Lbb1773:
	movq 24(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1775
	addq $-1, %rcx
	movq %rcx, 24(%rax)
	jmp Lbb1773
Lbb1775:
	addq $1, %rcx
	movq %rcx, 24(%rax)
	addq $72, %rax
Lbb1776:
	cmpl $0, (%rax)
	jnz Lbb1780
Lbb1777:
	movq 8(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1779
	addq $-1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1777
Lbb1779:
	addq $1, %rcx
	movq %rcx, 8(%rax)
	jmp Lbb1770
Lbb1780:
	addq $72, %rax
	jmp Lbb1776
Lbb1781:
	addq $-72, %rax
	jmp Lbb1772
Lbb1782:
	addq $1, %rcx
	movq %rcx, (%rax)
	addq $8, %rax
Lbb1783:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1788
	addq $-1, %rcx
	movq %rcx, (%rax)
	addq $-8, %rax
Lbb1785:
	cmpl $0, (%rax)
	jz Lbb1787
	addq $72, %rax
	jmp Lbb1785
Lbb1787:
	addq $-64, %rax
	jmp Lbb1783
Lbb1788:
	addq $64, %rax
	jmp Lbb1741
Lbb1789:
	addq $-72, %rax
Lbb1790:
	cmpl $0, (%rax)
	jnz Lbb1802
Lbb1791:
	movq 32(%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1793
	addq $-1, %rcx
	movq %rcx, 32(%rax)
	jmp Lbb1791
Lbb1793:
	movq %rax, %rcx
	leaq 8(%rcx), %rax
	movq 8(%rcx), %rdx
	leaq 4(%rdx), %rsi
	movq %rsi, 8(%rcx)
	addq $5, %rdx
	movq %rdx, 8(%rcx)
Lbb1794:
	movq (%rax), %rcx
	testl %ecx, %ecx
	jz Lbb1799
	addq $-1, %rcx
	movq %rcx, (%rax)
	leaq 72(%rax), %rcx
Lbb1796:
	movq (%rax), %rdx
	testl %edx, %edx
	jz Lbb1798
	addq $-1, %rdx
	movq %rdx, (%rax)
	addq $1, 72(%rax)
	jmp Lbb1796
Lbb1798:
	movq %rcx, %rax
	jmp Lbb1794
Lbb1799:
	addq $-1, 40(%rax)
	addq $-1, 256(%rax)
	addq $208, %rax
Lbb1800:
	cmpl $0, (%rax)
	jz Lbb1709
	subq $72, %rax
	jmp Lbb1800
Lbb1802:
	addq $-72, %rax
	jmp Lbb1790
Lbb1803:
	addq $24, %rax
	jmp Lbb33
Lbb1804:
	addq $-72, %rax
	jmp Lbb40
Lbb1805:
	xorl %eax, %eax
	popq %rdi
	popq %rsi
	leave
	ret
Lbb1806:
	addq $-72, %rax
	jmp Lbb17
/* end function main */

