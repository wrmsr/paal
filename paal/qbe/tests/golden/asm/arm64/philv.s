.text
.balign 16
.globl t0
t0:
	hint	#34
	mov	w0, #128
	mov	w2, #256
.L1:
	mov	w1, w2
	mov	w2, w0
	lsr	w0, w1, #1
	cbnz	w0, .L1
	mov	w0, w1
	ret
.type t0, @function
.size t0, .-t0
/* end function t0 */

.text
.balign 16
.globl t1
t1:
	hint	#34
	mov	w2, #256
	mov	w0, #128
.L5:
	mov	w1, w2
	mov	w2, w0
	lsr	w0, w1, #1
	cbnz	w0, .L5
	mov	w0, w1
	ret
.type t1, @function
.size t1, .-t1
/* end function t1 */

.section .note.GNU-stack,"",@progbits
