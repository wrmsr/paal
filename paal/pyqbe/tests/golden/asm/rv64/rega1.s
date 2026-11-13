.text
.balign 16
.globl f
f:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	li t0, 42
	mv t1, a0
	mv a0, t0
.L2:
	li t2, 1
	mv t0, a0
	sub a0, t1, t2
	sext.w t2, t0
	bnez t2, .L5
	li t2, 1
	sub t1, t1, t2
	sext.w t1, t1
	beqz t1, .L7
	mv t1, a0
	j .L2
.L5:
	li t2, 1
	sub t1, t1, t2
	sext.w t1, t1
	beqz t1, .L7
	mv t1, a0
	j .L2
.L7:
	mv a0, t0
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
